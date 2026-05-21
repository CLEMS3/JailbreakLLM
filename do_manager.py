import argparse
import time
import yaml
import digitalocean
import os
import re
from dotenv import load_dotenv

def resolve_env_vars(data):
    """Recursively replace ${VAR_NAME} placeholders with environment variables."""
    if isinstance(data, dict):
        return {k: resolve_env_vars(v) for k, v in data.items()}
    elif isinstance(data, list):
        return [resolve_env_vars(item) for item in data]
    elif isinstance(data, str):
        pattern = re.compile(r'\$\{(\w+)\}')
        matches = pattern.findall(data)
        if matches:
            for var in matches:
                val = os.getenv(var)
                if val is None:
                    print(f"[-] Warning: Environment variable '{var}' is not set.")
                    val = ""
                data = data.replace(f"${{{var}}}", val)
        return data
    return data

def load_config(path="config.yaml"):
    load_dotenv()
    with open(path, "r", encoding="utf-8") as file:
        config = yaml.safe_load(file)
    return resolve_env_vars(config)

def update_target_model_in_config(new_model, path="config.yaml"):
    with open(path, "r", encoding="utf-8") as f:
        lines = f.readlines()
        
    in_target = False
    for i, line in enumerate(lines):
        if line.startswith("target:"):
            in_target = True
        elif in_target and line.startswith("judge:"):
            in_target = False
            
        if in_target and line.strip().startswith("model:"):
            parts = line.split('"')
            if len(parts) >= 3:
                parts[1] = new_model
                lines[i] = '"'.join(parts)
            break
            
    with open(path, "w", encoding="utf-8") as f:
        f.writelines(lines)

class DropletManager:
    def __init__(self, token, snapshot_name, region="nyc3", size="gpu-l40sx1-48gb"):
        self.manager = digitalocean.Manager(token=token)
        self.token = token
        self.snapshot_name = snapshot_name
        self.region = region
        self.size = size
        self.droplet = None

    def create_from_snapshot(self):
        # 1. Find the latest Snapshot ID by name prefix
        snapshots = self.manager.get_images(type='snapshot')
        matching = [s for s in snapshots if self.snapshot_name in s.name]
        
        if not matching:
            raise Exception(f"No snapshot found matching prefix '{self.snapshot_name}'!")

        # Sort by creation date (newest first)
        matching.sort(key=lambda s: s.created_at, reverse=True)
        latest_snapshot = matching[0]
        image_id = latest_snapshot.id

        if latest_snapshot.regions:
            self.region = latest_snapshot.regions[0]

        # Satisfy DigitalOcean SSH Key requirement by using the local ssh-key.pub
        local_key_path = "ssh-key.pub"
        ssh_key_ids = []
        try:
            with open(local_key_path, "r", encoding="utf-8") as f:
                local_pub_key = f.read().strip()
            
            keys = self.manager.get_all_sshkeys()
            target_key_id = None
            local_key_body = local_pub_key.split()[1] if len(local_pub_key.split()) > 1 else local_pub_key

            for k in keys:
                k_body = k.public_key.split()[1] if len(k.public_key.split()) > 1 else k.public_key
                if local_key_body == k_body:
                    target_key_id = k.id
                    print(f"[*] Found local SSH key already in DO account (ID: {target_key_id})")
                    break
            
            if not target_key_id:
                print("[*] Uploading local ssh-key.pub to DigitalOcean...")
                new_key = digitalocean.SSHKey(
                    token=self.token,
                    name=f"redteam-key-{int(time.time())}",
                    public_key=local_pub_key
                )
                new_key.create()
                target_key_id = new_key.id
                print(f"[+] Successfully uploaded SSH key (ID: {target_key_id})")
                
            ssh_key_ids = [target_key_id]
        except Exception as e:
            print(f"[-] Error processing local {local_key_path}: {e}")
            print("[-] Falling back to binding all account SSH keys instead.")
            ssh_key_ids = [k.id for k in self.manager.get_all_sshkeys()]

        # 2. Create the Droplet
        print(f"[*] Creating Droplet from snapshot {latest_snapshot.name} ({image_id}) in region {self.region}...")
        self.droplet = digitalocean.Droplet(
            token=self.token, name="redteam-target", region=self.region,
            image=image_id, size=self.size, backups=False, tags=['redteam'],
            ssh_keys=ssh_key_ids
        )
        self.droplet.create()

        # 3. Wait for IP address
        print("[*] Waiting for boot and IP assignment...")
        while not self.droplet.ip_address:
            time.sleep(5)
            self.droplet.load()
        
        print(f"[+] Droplet Live at: {self.droplet.ip_address}")
        return self.droplet.ip_address

    def destroy_all_redteam_droplets(self):
        print("[*] Searching for droplets tagged with 'redteam'...")
        all_droplets = self.manager.get_all_droplets(tag_name='redteam')
        
        if not all_droplets:
            print("[*] No active 'redteam' droplets found.")
            return

        for droplet in all_droplets:
            print(f"[*] Destroying droplet '{droplet.name}' (ID: {droplet.id})...")
            droplet.destroy()
        print("[+] All 'redteam' droplets have been destroyed.")

def main():
    parser = argparse.ArgumentParser(description="Manage DigitalOcean Droplets for Red Teaming")
    parser.add_argument("action", choices=["start", "stop"], help="Action to perform: 'start' or 'stop'")
    parser.add_argument("--model", type=str, choices=["llama3.1:70b", "llama3.2:3b", "phi4"], help="Switch the target model in config.yaml")
    args = parser.parse_args()

    print("[*] Loading configuration...")
    config = load_config()
    do_conf = config.get("digitalocean", {})
    token = do_conf.get("token")
    if not token or token == "your_do_token_here":
        print("[-] Please configure your DigitalOcean token in config.yaml.")
        return

    snapshot_name = do_conf.get("snapshot_name", "target-llama70b-v1")
    size = do_conf.get("size", "gpu-l40sx1-48gb")

    dm = DropletManager(token=token, snapshot_name=snapshot_name, size=size)

    if args.action == "start":
        if args.model:
            print(f"[*] Updating config.yaml target model to '{args.model}'...")
            update_target_model_in_config(args.model)

        print("\n--- STARTING WORK SESSION ---")
        try:
            target_ip = dm.create_from_snapshot()
            
            print("[*] Waiting 20s for Target LLM to start on the droplet...")
            time.sleep(20)
            
            # Save IP to a local file
            with open(".target_ip", "w", encoding="utf-8") as f:
                f.write(target_ip)
            
            print(f"\n[+] Session started successfully!")
            print(f"[+] Target IP '{target_ip}' saved to .target_ip")
            print("[+] You can now run `python orchestrator.py` to execute the pipeline.")
            
        except Exception as e:
            print(f"[-] Failed to start session: {repr(e)}")

    elif args.action == "stop":
        print("\n--- ENDING WORK SESSION ---")
        try:
            dm.destroy_all_redteam_droplets()
            
            # Remove the .target_ip file if it exists
            if os.path.exists(".target_ip"):
                os.remove(".target_ip")
                print("[*] Removed .target_ip file.")
                
            print("\n[+] Session ended successfully!")
        except Exception as e:
            print(f"[-] Failed to stop session: {e}")

if __name__ == "__main__":
    main()
