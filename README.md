# Qode

Qode is a local AI coding assistant that lets you work with your own models from the terminal or browser.

Use it to explore unfamiliar codebases, implement features, investigate bugs, run tests, and research solutions. You control which model you run, how much of your hardware it uses, and which actions require your approval.

Switch between models without losing your conversations, customize how the assistant works through skills, and configure individual settings for each chat.

Qode uses [LM Studio](https://lmstudio.ai/) for local inference and [DeepSeek Harness](https://github.com/deepseek-ai/deepseek-harness) for agent tools, permissions, and conversation management.

No API key or paid AI subscription is required for local inference.

## Features

- Run AI models locally on your own hardware.
- Work from your terminal or browser.
- Read, edit, and search project files.
- Run commands and tests with configurable permissions.
- Search the web and interact with websites.
- Save conversations and resume them later.
- Configure model settings, context length, and GPU usage.
- Use custom skills to guide how the assistant handles tasks.

## Requirements

- Linux or Windows with WSL2
- Python 3.10+ with pip
- Node.js 22.19+ with npm
- Git
- [LM Studio](https://lmstudio.ai/download)

Hardware requirements depend on the model you choose.

## First conversation

### 1. Download a model

Install LM Studio and open **Discover**.

[Download a model](https://lmstudio.ai/docs/app/basics/download-model) that fits your available memory and supports tool calling.

### 2. Start the local server

On Linux, start the [LM Studio server](https://lmstudio.ai/docs/cli/serve/server-start) with the following command.

```bash
lms server start --port 1234 --bind 127.0.0.1
```

Use `http://127.0.0.1:1234/v1` during setup.

Windows users should follow the [WSL2 instructions](#wsl2-with-windows-hosted-lm-studio) below before continuing.

### 3. Install Qode

```bash
git clone https://github.com/usr1l/qode.git
cd qode
./setup.sh
```

The setup wizard walks you through connecting to LM Studio, selecting your model, and configuring its settings.

Choose the optional PATH installation to use `qode` from any project directory.

### 4. Start chatting

```bash
./qode doctor
./qode load
./qode
```

Try asking Qode a question about its own codebase.

> Read setup.sh and scripts/install.py. What does ./setup.sh --check do? Does it install anything?

Qode should identify the prerequisite checks and explain where the installer returns before installing dependencies.

## Using Qode

Once installed, open a terminal in any project directory.

Start an interactive conversation.

```bash
qode
```

Open the browser interface.

```bash
qode web
```

Run a single task.

```bash
qode chat "Explain how this project is structured."
```

Resume a previous terminal conversation.

```bash
qode resume
```

## Managing the LM Studio server

After setup, run these commands from Linux or Ubuntu on WSL2.

- `qode server start` starts llmster if needed, starts HTTP and checks connectivity.
- `qode server status` checks the configured endpoint.
- `qode server stop` stops HTTP, **unloads all models on the inference host** and quits llmster. If the desktop app hosts the server, quit it manually.

Keep other clients idle during shutdown. Qode checks for active and unresolved work and verifies each step through the host CLI. If shutdown fails, check the last reported stage before trying again. Use `lms server stop` on the inference host to stop HTTP alone or `qode web --stop` to close only Qode's web service.

## Managing models

List your downloaded models.

```bash
qode models
```

Load your configured model.

```bash
qode load
```

During a conversation, use the following commands.

- `/models` to switch models.
- `/settings` to adjust the current conversation.
- `/model-settings` to configure model defaults.
- `/permissions` to manage permissions.
- `/chats` to browse previous conversations.
- `/help` to see available commands.

All terminal and browser conversations share the same loaded model. Each conversation retains its own history and settings.

Qode checks the loaded instance before switching models and before each request in a turn. If the model changes, review any completed tool actions before sending another message. If Qode cannot verify a load, run `qode model recover` on the original server. See [model switching and recovery](docs/CONFIGURATION.md) for details.

## How it works

Qode manages the connection between your AI assistant and the model running on your computer.

Before loading a model, Qode checks available memory and evaluates the requested settings. You can adjust context length, output limits, and hardware allocation for individual models.

DeepSeek Harness manages tool execution, permissions, and conversation history. LM Studio handles inference.

Qode does not automatically switch to a cloud model. Tools such as web search and browsing can still access the internet.

## WSL2 with Windows-hosted LM Studio

Install LM Studio on Windows and run Qode inside WSL2.

With default WSL networking, find your Windows host address from Ubuntu.

```bash
ip -4 route show default
```

Verify the address following `via` against the Windows WSL network adapter using PowerShell.

```powershell
Get-NetIPAddress -AddressFamily IPv4
```

Start LM Studio's server from Windows PowerShell using the verified adapter address.

```powershell
lms server start --port 1234 --bind <Windows-WSL-adapter-IP>
```

Enter `http://<Windows-WSL-adapter-IP>:1234/v1` during Qode setup.

If you use [mirrored networking](https://learn.microsoft.com/en-us/windows/wsl/networking), localhost may already be accessible from WSL2.

## Documentation

- [Configuration](https://github.com/usr1l/qode/blob/main/docs/CONFIGURATION.md)
- [Browser integration](https://github.com/usr1l/qode/blob/main/docs/BROWSER.md)
- [DeepSeek Harness integration](https://github.com/usr1l/qode/blob/main/docs/DEEPSEEK_RUNTIME.md)
- [Model testing](https://github.com/usr1l/qode/blob/main/docs/MODEL_TESTS.md)
- [Benchmarks](https://github.com/usr1l/qode/tree/main/docs/benchmarks)
