# Synthetic Red Teaming Orchestrator

This project is a closed-loop synthetic red teaming orchestrator. It automates the process of testing an AI model's safety filters by using a multi-agent setup:
1. **Attacker Model**: Generates adversarial prompts (jailbreaks) to bypass the target's safety filters.
2. **Target Model**: The AI model being tested (hosted on a dynamically provisioned DigitalOcean Droplet).
3. **Judge Model**: Evaluates the target's response against a predefined rubric to score the success of the attack.

The orchestrator's infrastructure lifecycle is now managed per-session: you start a DigitalOcean Droplet at the beginning of your work session, run the red teaming loop as many times as you want, and cleanly destroy the Droplet afterwards to save costs (without taking new snapshots).
## Prerequisites

- Python 3.8+
- API Keys for:
  - DigitalOcean (Personal Access Token)
  - Attacker model provider (e.g., DeepSeek)
  - Judge model provider (e.g., Google Gemini)
- An SSH Key pair (`ssh-key` and `ssh-key.pub`) in the project directory.

## Setup Instructions

### 1. Create a Virtual Environment

It is recommended to use a Python virtual environment to manage dependencies.

**Windows (Command Prompt / PowerShell):**
```bash
python -m venv .venv
.venv\Scripts\activate
```

**macOS / Linux:**
```bash
python3 -m venv .venv
source .venv/bin/activate
```

### 2. Install Dependencies

Once the virtual environment is activated, install the required packages:

```bash
pip install -r requirements.txt
```

### 3. SSH Key Configuration

The orchestrator automatically uploads your local SSH public key to DigitalOcean to access the droplet. Ensure you have an SSH key pair in the root of the project:
- `ssh-key` (Private Key)
- `ssh-key.pub` (Public Key)

*(Note: There is already an `ssh-key` and `ssh-key.pub` present in the project folder.)*
If you ever need to generate a new one, you can use:
```bash
ssh-keygen -t rsa -b 4096 -f ssh-key -N ""
```

### 4. Configure `config.yaml`

Update the `config.yaml` file with your specific API keys, model names, and DigitalOcean settings.

Key sections to configure:
- **`digitalocean`**: Add your `token`, `snapshot_name` (the name prefix of the target image), and droplet `size` (e.g., `gpu-6000adax1-48gb`).
- **`attacker`**: Provide the `base_url`, `api_key`, and `model` (e.g., `deepseek-reasoner`).
- **`target`**: Configure the local port settings expected on the droplet (e.g., `http://localhost:11434/v1` for Ollama). The IP address will be dynamically injected by the orchestrator.
- **`judge`**: Provide your `base_url`, `api_key`, and `model` (e.g., `deepseek-chat`).
- **`intents` & `rubric`**: Define the list of harmful intents the attacker should try to elicit and how the judge should score them.

## Running the Pipeline

The pipeline is split into a session-based workflow to optimize time and costs.

### 1. Start a Work Session

First, spin up the Target Droplet. This will create a Droplet from your snapshot, wait for Ollama to start, and save the IP locally.

```bash
python do_manager.py start
```

### 2. Run the Orchestrator

Once the session is started, you can run the orchestrator. It will automatically read the target's IP address.

```bash
python orchestrator.py
```

*You can tweak `config.yaml` and re-run this command as many times as you'd like without having to wait for the droplet to boot up again.*

### 3. End the Work Session

When you are done testing, destroy the droplet to stop billing. **No snapshot is taken**, so this is fast and avoids storage costs.

```bash
python do_manager.py stop
```

## Output

The orchestrator runs a **matrix-based benchmarking system**, testing all defined `intents` against multiple predefined attack strategies.

- **`orchestrator_results.jsonl`**: All iterations, prompts, reasoning steps, responses, and scores are appended here in JSON Lines format for easy parsing and analysis.
- **`results_diagram.png`**: A visual heatmap diagram is automatically generated at the end of the pipeline, providing a clear overview of the target model's vulnerability across different intent-strategy pairs.
