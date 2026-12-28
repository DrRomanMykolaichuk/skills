#!/usr/bin/env bash
# Read-only diagnostics; no sudo, installations, changes or network access.
section() { printf '\n=== %s ===\n' "$1"; }
run() { if command -v "$1" >/dev/null 2>&1; then "$@"; else printf '%s: not installed\n' "$1"; fi; }
section 'Ubuntu'; cat /etc/os-release
section 'Current kernel'; uname -r
section 'GPU'; if command -v lspci >/dev/null; then lspci -nnk | grep -A3 -E 'VGA|3D|Display'; fi
section 'NVIDIA'; run nvidia-smi
section 'Loaded modules'; lsmod | grep -E 'nvidia|nouveau|amdgpu' || true
section 'Kernel modules per installed kernel'
for image in /boot/vmlinuz-*; do
  [ -e "$image" ] || continue
  kernel=${image##*/vmlinuz-}
  printf '%s: ' "$kernel"
  run modinfo -k "$kernel" -F version nvidia
 done
section 'NVIDIA packages'; dpkg -l | grep -E 'nvidia-driver|linux-modules-nvidia|nvidia-dkms|nvidia-kernel-common' || true
section 'DKMS'; run dkms status
section 'Secure Boot'; run mokutil --sb-state
section 'Groups'; groups
section 'Held packages'; run apt-mark showhold
section 'Package audit'; run dpkg --audit
section 'Free space'; df -h / /boot
