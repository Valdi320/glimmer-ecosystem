# Optional local runtime adapter

This block ports the existing Glimmer launcher’s resource stop thresholds to a generic, explicitly configured local launcher. It does not redistribute or download model weights, engines, CUDA libraries, or third-party assets. The original private machine scheduler is not copied.

Linux, Python 3.11+, an explicitly trusted compatible llama-server executable, model GGUF that you are authorized to use, and (CUDA mode) NVIDIA driver/nvidia-smi. Use the user's normal system resources; this cooperative per-user lock does not coordinate arbitrary applications that ignore it. The caller must choose a new dedicated private directory outside the repository. No automatic discovery or privilege changes.

Inspect resources:
```sh
python3 -m glimmer_core.runtime inspect --backend cuda --index 0
```

Create a local state directory mode 0700 and a user-generated private API-key file mode 0600 containing one random ASCII key; do not share or commit that file. Then explicitly provide paths and local endpoint:
```sh
python3 -m glimmer_core.runtime serve --engine /YOUR/ENGINE/llama-server --model /YOUR/MODEL/model.gguf --key-file /YOUR/PRIVATE/key --state-dir /YOUR/PRIVATE/state --backend cuda --min-vram-mib 14336
```

The example VRAM requirement is for one specific large-model profile, not a universal model fit guarantee. Choose an appropriate requirement for your hardware and model; startup refuses low RAM/VRAM, unstable swap, or busy GPU. CPU mode uses no CUDA devices and requires room for the model plus a margin. The optional profile dflash2 reproduces the flags of the previously verified 32K native Glimmer llama.cpp profile and requires a compatible build and explicit separate draft GGUF; it uses the installed profile's load-mode setting (LLAMA_ARG_LOAD_MODE=none). It is not supported by every llama.cpp version. This block does not install or change drivers, does not automatically fall back to another engine/model, and stops only the child it owns.

The server binds to numeric loopback, uses local API authentication, writes a private engine log, and can be stopped with Ctrl+C. Its resource guard stops on RAM below 2048 MiB, swap growth over 512 MiB, a configured blocked process, insufficient free VRAM, or unavailable monitoring. The guard checks six samples before startup. Do not copy model files, private logs, keys or runtime state into the repository. An engine provided by the user must be trusted; the runtime lock and monitor are not a full sandbox.

The tests use synthetic resource readings and an owned child. Additionally, a separate real CUDA trial with an explicitly supplied compatible llama.cpp DFlash2 build and local model completed a response, a three-step plan and two stable reviews, then closed and released the port. That is one compatible profile, not a guarantee of other hardware or engines. A smaller output budget correctly returned an incomplete plan rather than falsely certifying it.
