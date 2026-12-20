from real_audio_restore.core.device import build_device_profile


def test_cuda_24gb_enables_xl() -> None:
    prof = build_device_profile(
        backend="cuda",
        device_name="RTX 4090",
        os_name="Windows",
        arch="AMD64",
        system_ram_gb=32.0,
        vram_gb=24.0,
    )
    assert prof.precision == "bf16"
    assert prof.acestep_tier == "xl"
    assert prof.use_cpu_offload is False


def test_cuda_8gb_uses_offload() -> None:
    prof = build_device_profile(
        backend="cuda",
        device_name="RTX 4060",
        os_name="Windows",
        arch="AMD64",
        system_ram_gb=16.0,
        vram_gb=8.0,
    )
    assert prof.precision == "fp16"
    assert prof.acestep_tier == "base"
    assert prof.use_cpu_offload is True


def test_mps_32gb_enables_base() -> None:
    prof = build_device_profile(
        backend="mps",
        device_name="Apple M3 Max",
        os_name="Darwin",
        arch="arm64",
        system_ram_gb=32.0,
    )
    assert prof.backend == "mps"
    assert prof.acestep_tier == "base"


def test_cpu_disables_acestep() -> None:
    prof = build_device_profile(
        backend="cpu",
        device_name="x86_64",
        os_name="Linux",
        arch="x86_64",
        system_ram_gb=16.0,
    )
    assert prof.acestep_tier == "disabled"
    assert prof.precision == "fp32"
