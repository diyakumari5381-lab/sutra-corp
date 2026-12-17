# SUTRA-Corp (`PRANA-M` + `SUTRA-10M`) Cloud & Edge Platform (Port 7860)

A modular, **100% Zero External LLM API** neuro-symbolic platform featuring our **L6 Lightweight Bilingual (Hindi/Hinglish/English) Parser**, **Channel-A (0-ULP `FP64` + `uint8 SI8`)**, **16,384-Bucket `256-bit` SimHash Router**, **Persistent `mmap` SoA/4B CSR Vault**, **Conditional `RAM < 75%` Image & Video Retention**, **24x7 Wikipedia/arXiv Research Workers + 10-Min Self-Practice + `256-bit` Duplicate Blocker**, **Auto 3D WebGL Lab**, **Shaam Ki Automatic Evening Report**, and **Port 7860 Free Cloud Docker Deployment**.

---

## Run & Deploy Commands

### 1. Run Backend Integration Tests
```powershell
python -u "sutra_corp/backend/tests/test_sutra_corp.py"
```

### 2. Local Run on Port `7860` (`http://127.0.0.1:7860/`)
```powershell
.\sutra_corp\run_local.ps1
```
*(Or manually inside `sutra_corp/backend`: `set SUTRA_PORT=7860 && python -m app.main`)*

### 3. Free Cloud Deployment (Hugging Face Spaces / Render — Port `7860`)
- **`Dockerfile`** (`sutra_corp/Dockerfile`): Builds lightweight `python:3.12-slim` container running `uvicorn app.api:app --host 0.0.0.0 --port 7860 --workers 1` with `frontend/out` pre-bundled.
- **`render.yaml`** (`sutra_corp/render.yaml`): Ready for one-click Render Free Web Service deployment on port `7860`.
- **Mobile Connection:** Open tab `6. Access Tiers & Cloud Port 7860` and enter your cloud URL (`https://<your-space>.hf.space` or `http://<LAN-IP>:7860`) to connect any mobile device directly.
