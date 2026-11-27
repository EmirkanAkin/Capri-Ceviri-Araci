"""OPUS-MT / NLLB'yi ekran kartında çalıştırmak için isteğe bağlı NVIDIA cuBLAS: yalnızca gereken DLL'ler açılır,
SHA-256 doğrulanır, onay alınmadan hiçbir şey indirilmez."""
import hashlib
import io
import zipfile

import pytest

import app_modern
import gpu_runtime
from test_app import make_bridge, run_sync  # noqa: F401


def _wheel_bytes() -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("nvidia/cublas/bin/cublas64_12.dll", b"A" * 100)
        zf.writestr("nvidia/cublas/bin/cublasLt64_12.dll", b"B" * 200)
        zf.writestr("nvidia/cublas/bin/nvblas64_12.dll", b"C" * 50)      # gerekmez, açılmamalı
        zf.writestr("nvidia/cublas/include/cublas.h", b"x")
    return buf.getvalue()


@pytest.fixture
def fake_pypi(tmp_path, monkeypatch):
    data = _wheel_bytes()
    monkeypatch.setattr(gpu_runtime, "RUNTIME_DIR", tmp_path / "runtime")
    monkeypatch.setattr(gpu_runtime, "SITE_DIR", tmp_path / "runtime" / "site-packages")
    monkeypatch.setattr(gpu_runtime, "CUBLAS_DIR", tmp_path / "runtime" / "site-packages" / "nvidia" / "cublas" / "bin")
    monkeypatch.setattr(gpu_runtime, "_add_dll_dir", lambda p: None)
    state = {"sha": hashlib.sha256(data).hexdigest()}

    class Resp:
        def __init__(self, url):
            self.url = url

        def json(self):
            return {"urls": [{"filename": "nvidia_cublas_cu12-12.9.2.10-py3-none-win_amd64.whl", "url": "https://x/w.whl",
                              "digests": {"sha256": state["sha"]}}]}

    def fake_download(url, target, log, progress, label, sha):
        if sha != hashlib.sha256(data).hexdigest():
            raise RuntimeError("doğrulanamadı")
        target.write_bytes(data)

    monkeypatch.setattr(gpu_runtime.requests, "get", lambda url, **k: Resp(url))
    monkeypatch.setattr(gpu_runtime, "_download", fake_download)
    return state


def test_install_cublas_extracts_only_needed_dlls(fake_pypi):
    assert not gpu_runtime.cublas_ready()
    gpu_runtime.install_cublas(log=lambda m: None)
    assert gpu_runtime.cublas_ready()
    names = sorted(p.name for p in gpu_runtime.CUBLAS_DIR.iterdir())
    assert names == ["cublas64_12.dll", "cublasLt64_12.dll"]
    assert not list((gpu_runtime.RUNTIME_DIR / "downloads").glob("*.whl"))     # paket silinir


def test_install_cublas_rejects_bad_hash(fake_pypi):
    fake_pypi["sha"] = "0" * 64
    with pytest.raises(RuntimeError):
        gpu_runtime.install_cublas(log=lambda m: None)
    assert not gpu_runtime.cublas_ready()


def test_bridge_asks_before_downloading_cublas(tmp_path, monkeypatch, fake_pypi):
    bridge = make_bridge(tmp_path, monkeypatch)
    bridge._gpu = {"name": "RTX", "vram_gb": 12.0}
    monkeypatch.setattr(bridge, "model_status", lambda: {})
    monkeypatch.setattr(app_modern.prov, "release_offline_engines", lambda: None)
    monkeypatch.setattr(bridge, "_ask", lambda *a, **k: False)
    run_sync(bridge, "install_cublas")
    assert not gpu_runtime.cublas_ready()
    monkeypatch.setattr(bridge, "_ask", lambda *a, **k: True)
    run_sync(bridge, "install_cublas")
    assert gpu_runtime.cublas_ready()


def test_bridge_refuses_without_nvidia(tmp_path, monkeypatch, fake_pypi):
    bridge = make_bridge(tmp_path, monkeypatch)
    bridge._gpu = {"name": "Ekran kartı algılanmadı", "detail": "CPU", "cuda": False}
    monkeypatch.setattr(bridge, "_ask", lambda *a, **k: True)
    run_sync(bridge, "install_cublas")                      # hata bildirimi; hiçbir şey indirilmez
    assert not gpu_runtime.cublas_ready()
