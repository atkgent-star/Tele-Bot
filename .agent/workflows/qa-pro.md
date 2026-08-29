---
description: QA Pro v4.0 - 10-Layer Contract-Driven Quality Gate (Anti-Hallucination & Reality-Audit Edition)
---

# /qa-pro — Institutional Quality Gate v4.0

> **TRIẾT LÝ CỐT LÕI**: QA Pro không TIN code. QA Pro KIỂM CHỨNG code bằng **bằng chứng thực thi thực tế (Execution Evidence)**.
>
> **Bài học xương máu v3.0→v4.0**: Trong v3.0, Layer 7 chỉ nói "đối chiếu với Sprint Plan" mà **không chỉ định đọc file nào**. AI tự phát minh assertion thay vì đọc `requirement-contract.json` → bỏ sót toàn bộ tính năng chưa implement dù code PASS unit test.
>
> **Nguyên tắc bất di bất dịch v4.0**: Mọi assertion PHẢI đọc từ `requirement-contract.json` (output của `/plan`). Mọi tính năng PHẢI được kiểm tra đủ **3 tầng: Backend Engine → API Endpoint → Frontend UI Control**. Thiếu 1 tầng = ❌ FAIL.

---

## ⚠️ ANTI-PATTERNS BỊ CẤM TUYỆT ĐỐI

1. ❌ **CẤM "PASS by Reading"**: Không được đọc code rồi kết luận "trông có vẻ đúng" mà không chạy lệnh thực tế.
2. ❌ **CẤM "PASS by Trust"**: Phải chạy lệnh test mới trong phiên này, không lấy kết quả cũ.
3. ❌ **CẤM Skip Layer**: Không được bỏ qua bất kỳ Layer nào. Nếu thiếu → Báo **QA PARTIAL / FAILED**.
4. ❌ **CẤM "Alignment bằng cảm tính"**: Mọi Acceptance Criteria / Gap phải được chứng minh bằng script assertion cụ thể.
5. ❌ **CẤM tự phát minh assertion ở Layer 7**: Assertion PHẢI đọc trực tiếp từ `requirement-contract.json`. Nếu file chưa tồn tại → Báo FAIL và yêu cầu user chạy `/plan` trước.
6. ❌ **CẤM "Backend PASS = Feature DONE"**: Một tính năng chỉ được PASS khi đủ cả 3 tầng: Backend Engine + API Endpoint + Frontend UI Control. Thiếu bất kỳ tầng nào = Feature chưa hoàn thiện.

---

## 📋 QUY TRÌNH 10 TẦNG (10-LAYER CONTRACT-DRIVEN EXECUTION GATE)

```mermaid
graph TD
    L0["Layer 0: Reality Audit — Đọc Code Thật + Scope Declaration"]
    L1["Layer 1: Contract Source Verification — Đọc requirement-contract.json"]
    L2["Layer 2: Environment & py_compile"]
    L3["Layer 3: Security & Payload Filter Guard"]
    L4["Layer 4: Unit Test + Negative Path Testing"]
    L5["Layer 5: Interface Contract Testing (Module A ↔ Module B)"]
    L6["Layer 6: End-to-End Smoke Test (Data Thật)"]
    L7["Layer 7: Performance & Latency SLA"]
    L8["Layer 8: 3-Tier Feature Compliance Assertion (Backend + API + UI)"]
    L9["Layer 9: UI DOM Compliance Audit (Frontend Source Grep)"]
    L10["Layer 10: Full Regression Guard"]

    L0 --> L1 --> L2 --> L3 --> L4 --> L5 --> L6 --> L7 --> L8 --> L9 --> L10
```

---

### 🔧 LAYER 0: REALITY AUDIT — ĐỌC CODE THẬT & SCOPE DECLARATION (MANDATORY)

**Mục đích**: Xác định đúng phạm vi kiểm thử, đọc code thật bằng `view_file`, chống Confirmation Bias.

AI BẮT BUỘC:
1. Dùng `view_file` đọc code thật của **TẤT CẢ file trong scope sprint** (trích xuất `[File:Dòng X-Y]`).
2. Kiểm tra **5 Invariants Định Lượng Hệ Thống** (DinhSo-specific):
   - `assert pnl_10y > 0 and dsr >= 0.95` (Two-Tier Gate trong `base_stream_trainer.py`)
   - `assert EMBARGO_DAYS == 30` (Cô lập Lookahead trong `base_stream_trainer.py`)
   - `assert get_vault_cutoff_date() == "2026-04-18"` (Single-source trong `partition_manifest.json`)
   - `assert model_inference.py` transforms `_pca_encoder.pkl` (Transform Parity khi Live)
   - `assert dynamic_leverage_policy.py` có 3 tầng Circuit Breaker (10%/20%/30%)
3. **Nếu bất kỳ invariant nào FAIL** → DỪNG NGAY, báo user, verdict = ❌ **QA FAILED**.

---

### 🔧 LAYER 1: CONTRACT SOURCE VERIFICATION (MỚI — MANDATORY ĐẦU TIÊN)

**Mục đích**: Xác định nguồn sự thật duy nhất để Layer 8 assertion. **Không có file này = không có Layer 8.**

AI BẮT BUỘC:
1. Kiểm tra xem `docs/planning/requirement-contract.json` có tồn tại không.
2. Nếu KHÔNG tồn tại:
   ```
   ⚠️ [Layer 1 BLOCKED] requirement-contract.json chưa được tạo.
   Chạy /plan trước để tạo contract, sau đó mới chạy /qa-pro.
   Layer 8 và Layer 9 sẽ bị SKIP và tính là FAIL.
   ```
3. Nếu tồn tại → Đọc toàn bộ file, liệt kê:
   - Tổng số Feature IDs
   - Tổng số Acceptance Criteria (AC)
   - Số lượng AC có `backend_evidence`, `api_evidence`, `frontend_evidence`
   - Khóa vào bộ nhớ làm "Nguồn Sự Thật" cho Layer 8 và Layer 9.

```bash
# Kiểm tra contract tồn tại và đọc summary
python -c "
import json, os
path = 'docs/planning/requirement-contract.json'
if not os.path.exists(path):
    print('CONTRACT_MISSING')
    exit(1)
with open(path) as f:
    c = json.load(f)
features = c.get('features', [])
total_ac = sum(len(f.get('acceptance_criteria', [])) for f in features)
print(f'CONTRACT_LOADED: {len(features)} features, {total_ac} ACs')
for feat in features:
    print(f'  [{feat[\"feature_id\"]}] {feat[\"name\"]} — {len(feat.get(\"acceptance_criteria\", []))} ACs')
"
```

**Pass Criteria**: File tồn tại, tất cả features có ít nhất 1 AC với đủ 3 evidence fields.

---

### 🔧 LAYER 2: ENVIRONMENT & SYNTAX COMPILATION

**Mục đích**: Bảo đảm toàn bộ file sửa đổi không có lỗi cú pháp hay import crash.
```bash
python -m py_compile [danh_sách_file_trong_scope]
```
**Pass Criteria**: Zero SyntaxError, Zero ImportError.

---

### 🔧 LAYER 3: SECURITY & PAYLOAD FILTER GUARD

**Mục đích**: Phát hiện lộ API key, secrets, và kiểm tra bộ lọc Cloud Payload (< 50MB, cấm `.jsonl`/`.db`).
```bash
python -c "
import os, glob
# Check no secrets exposed
for pattern in ['*.pem', '*.key', '.env.production']:
    found = glob.glob(pattern, recursive=True)
    assert not found, f'SECRET_EXPOSED: {found}'
print('SECURITY_SCAN_PASSED')
"
```
**Pass Criteria**: Không có secret lộ lọt; Payload Cloud Train tuân thủ whitelist < 50MB.

---

### 🔧 LAYER 4: UNIT TEST + NEGATIVE PATH TESTING

**Mục đích**: Kiểm thử logic đơn vị và các kịch bản lỗi biên.
```bash
python -m pytest tests/test_[module].py -v --tb=short
```
**Bắt buộc kiểm tra Negative Path**:
- Input rỗng / None → Graceful fallback.
- Input chứa NaN / Inf → Xử lý an toàn.
- DB Lock / Timeout → Retry hoặc fail-safe.

**Pass Criteria**: 100% test trong scope PASSED.

---

### 🔧 LAYER 5: INTERFACE CONTRACT TESTING (Module A ↔ Module B)

**Mục đích**: Đảm bảo **Output của Module A khớp 100% với Input của Module B** (schema parity).
- Trainer xuất `_pca_encoder.pkl` và `_threshold.json` ↔ Inference nạp và transform đúng số chiều.
- Allocator đọc đúng schema từ `partition_manifest.json`.
- API endpoint trả về schema mà Frontend component expect.

**Pass Criteria**: Khớp 100% schema và signature giữa các modules.

---

### 🔧 LAYER 6: END-TO-END SMOKE TEST (Full Data Pipeline — Không dùng Mock)

**Mục đích**: Chạy luồng dữ liệu thật từ đầu đến cuối.
Tạo script `.abi_cache/tmp/smoke_test_[sprint].py`:
1. Nạp data thật từ SQLite / Parquet.
2. Build features & PCA Transform.
3. Chạy model predict / scoring.
4. Đưa qua Dynamic Circuit Breaker tính stake.
5. Ghi log audit.

**Pass Criteria**: Toàn bộ luồng E2E hoàn tất 0 exception.

---

### 🔧 LAYER 7: PERFORMANCE & LATENCY SLA

**Mục đích**: Đo đạc thời gian thực thi.
- Chạy tối thiểu 10 vòng lặp, tính Median latency.
- **SLA Target**: Live Inference < 200ms per record; Feature Engineering < 5.0s per batch.

**Pass Criteria**: Median latency đạt chuẩn SLA.

---

### 🔧 LAYER 8: 3-TIER FEATURE COMPLIANCE ASSERTION (CỐT LÕI MỚI — MANDATORY)

**Mục đích**: Đọc `requirement-contract.json` → Assert từng AC đủ cả **3 tầng: Backend Engine + API Endpoint + Frontend UI**. Đây là layer thay thế hoàn toàn Layer 7 cũ (Architecture Evidence tự phát minh).

**Quy tắc bất di bất dịch**:
- Không được tự viết assertion dựa trên "cảm giác". Phải đọc từ contract.
- Mỗi AC phải pass đủ 3 sub-check: backend ✓ + api ✓ + frontend ✓.
- Bất kỳ AC nào fail 1 trong 3 → Feature đó = ❌ INCOMPLETE.

```python
# .abi_cache/tmp/feature_compliance_[sprint].py
import json, os, re, sys

def check_backend(evidence):
    """Kiểm tra backend engine: file tồn tại + function/key/field có trong code"""
    if not evidence:
        return False, "No backend_evidence defined"
    
    # Kiểm tra file tồn tại
    source = evidence.get("source_file", "")
    if source and not os.path.exists(source):
        return False, f"FILE_MISSING: {source}"
    
    # Kiểm tra function/key tồn tại trong file
    if source:
        with open(source) as f:
            content = f.read()
        pattern = evidence.get("grep_pattern", "")
        if pattern and pattern not in content:
            return False, f"PATTERN_NOT_FOUND: '{pattern}' in {source}"
    
    # Kiểm tra config key trong JSON file
    config_key = evidence.get("config_key", "")
    if config_key:
        cfg_file, field = config_key.split("#") if "#" in config_key else (config_key, "")
        if not os.path.exists(cfg_file):
            return False, f"CONFIG_MISSING: {cfg_file}"
        if field:
            with open(cfg_file) as f:
                cfg = json.load(f)
            # Navigate nested keys: "cloud_train.enabled"
            keys = field.split(".")
            node = cfg
            for k in keys:
                if not isinstance(node, dict) or k not in node:
                    return False, f"CONFIG_KEY_MISSING: {field} in {cfg_file}"
                node = node[k]
    
    return True, "BACKEND_OK"

def check_api(evidence):
    """Kiểm tra API endpoint đã đăng ký trong dinhso_engine.py"""
    if not evidence:
        return False, "No api_evidence defined"
    endpoint = evidence.get("endpoint", "")
    if not endpoint:
        return True, "API_SKIPPED (no endpoint required)"
    
    engine_files = [
        "src/dinhso_engine.py",
        "src/api/routes.py",
    ]
    method, path = endpoint.split(" ", 1) if " " in endpoint else ("GET", endpoint)
    # Tìm decorator @app.route hoặc @app.get/post
    patterns = [
        f'"{path}"',
        f"'{path}'",
        f"@app.{method.lower()}",
        path.split("?")[0],  # Bỏ query params
    ]
    for ef in engine_files:
        if not os.path.exists(ef):
            continue
        with open(ef) as f:
            content = f.read()
        # Kiểm tra cả path và method trong cùng file
        path_clean = path.split("?")[0]
        if path_clean in content:
            return True, f"API_OK: {endpoint} found in {ef}"
    
    return False, f"API_ENDPOINT_MISSING: {endpoint}"

def check_frontend(evidence):
    """Kiểm tra Frontend JSX component có control/binding tương ứng"""
    if not evidence:
        return False, "No frontend_evidence defined"
    component = evidence.get("component", "")
    jsx_pattern = evidence.get("jsx_pattern", "")
    element_id = evidence.get("element_id", "")
    
    if not component:
        return True, "FRONTEND_SKIPPED (no component required)"
    
    # Tìm file component (có thể ở nhiều đường dẫn)
    search_paths = [
        f"src/frontend_app/src/components/{component}",
        f"src/frontend_app/src/pages/{component}",
        f"src/frontend_app/src/{component}",
    ]
    component_path = None
    for sp in search_paths:
        if os.path.exists(sp):
            component_path = sp
            break
    
    if not component_path:
        return False, f"COMPONENT_FILE_MISSING: {component}"
    
    with open(component_path) as f:
        jsx_content = f.read()
    
    # Kiểm tra JSX pattern
    if jsx_pattern and jsx_pattern not in jsx_content:
        return False, f"JSX_PATTERN_MISSING: '{jsx_pattern}' not found in {component}"
    
    # Kiểm tra element ID nếu có
    if element_id and element_id not in jsx_content:
        return False, f"ELEMENT_ID_MISSING: id='{element_id}' not found in {component}"
    
    return True, f"FRONTEND_OK: {jsx_pattern or element_id} in {component}"

# ========== MAIN ASSERTION LOOP ==========
with open("docs/planning/requirement-contract.json") as f:
    contract = json.load(f)

total = 0
passed = 0
failed_items = []

for feat in contract.get("features", []):
    print(f"\n🔍 Feature: [{feat['feature_id']}] {feat['name']}")
    for ac in feat.get("acceptance_criteria", []):
        total += 1
        ac_id = ac["ac_id"]
        desc = ac["description"]
        
        be_ok, be_msg = check_backend(ac.get("backend_evidence", {}))
        api_ok, api_msg = check_api(ac.get("api_evidence", {}))
        fe_ok, fe_msg = check_frontend(ac.get("frontend_evidence", {}))
        
        if be_ok and api_ok and fe_ok:
            passed += 1
            print(f"  ✅ {ac_id}: {desc}")
            print(f"     Backend: {be_msg} | API: {api_msg} | Frontend: {fe_msg}")
        else:
            failed_items.append({
                "ac_id": ac_id,
                "feature": feat["name"],
                "desc": desc,
                "backend": (be_ok, be_msg),
                "api": (api_ok, api_msg),
                "frontend": (fe_ok, fe_msg),
            })
            print(f"  ❌ {ac_id}: {desc}")
            if not be_ok: print(f"     🔴 BACKEND FAIL: {be_msg}")
            if not api_ok: print(f"     🔴 API FAIL: {api_msg}")
            if not fe_ok: print(f"     🔴 FRONTEND FAIL: {fe_msg}")

print(f"\n{'='*60}")
print(f"📊 KẾT QUẢ LAYER 8: {passed}/{total} ACs passed")
if failed_items:
    print(f"\n🚨 {len(failed_items)} Gaps chưa đóng:")
    for item in failed_items:
        print(f"  ❌ {item['ac_id']} ({item['feature']}): {item['desc']}")
    sys.exit(1)
else:
    print("✅ ALL_FEATURES_3TIER_VERIFIED")
```

**Pass Criteria**: `passed == total`. Bất kỳ AC nào fail → Sprint chưa hoàn thiện.

---

### 🔧 LAYER 9: UI DOM COMPLIANCE AUDIT (MỚI — Frontend Source Grep)

**Mục đích**: Kiểm tra tổng thể giao diện Frontend có **đủ các control tương ứng với toàn bộ tính năng** trong contract, kể cả những tính năng mà AI có thể quên thêm vào Layer 8.

**Phương pháp**: Grep toàn bộ JSX source để xác nhận sự tồn tại của:
1. Tất cả `element_id` trong contract đều có trong JSX source.
2. Không có TODO / placeholder chưa implement cho tính năng trong scope.
3. Tất cả API call functions được import đúng trong component.

```python
# .abi_cache/tmp/ui_audit_[sprint].py
import json, os, re

with open("docs/planning/requirement-contract.json") as f:
    contract = json.load(f)

# Thu thập tất cả frontend requirements
all_frontend = []
for feat in contract.get("features", []):
    for ac in feat.get("acceptance_criteria", []):
        fe = ac.get("frontend_evidence", {})
        if fe.get("component") and fe.get("jsx_pattern"):
            all_frontend.append({
                "ac_id": ac["ac_id"],
                "feature": feat["name"],
                "component": fe["component"],
                "jsx_pattern": fe["jsx_pattern"],
                "api_import": fe.get("api_import_required", ""),
            })

# Kiểm tra từng requirement
ui_gaps = []
for req in all_frontend:
    comp = req["component"]
    comp_paths = [
        f"src/frontend_app/src/components/{comp}",
        f"src/frontend_app/src/pages/{comp}",
    ]
    content = None
    for p in comp_paths:
        if os.path.exists(p):
            with open(p) as f:
                content = f.read()
            break
    
    if content is None:
        ui_gaps.append(f"❌ {req['ac_id']}: Component file MISSING — {comp}")
        continue
    
    # Kiểm tra JSX pattern
    if req["jsx_pattern"] not in content:
        ui_gaps.append(f"❌ {req['ac_id']}: JSX_PATTERN_MISSING — '{req['jsx_pattern']}' in {comp}")
    
    # Kiểm tra API function được import
    if req["api_import"] and req["api_import"] not in content:
        ui_gaps.append(f"❌ {req['ac_id']}: API_IMPORT_MISSING — '{req['api_import']}' not imported in {comp}")

# Report
if ui_gaps:
    print(f"🚨 UI DOM COMPLIANCE: {len(ui_gaps)} gaps found:")
    for gap in ui_gaps:
        print(f"  {gap}")
    raise SystemExit(1)
else:
    print(f"✅ UI_DOM_COMPLIANCE_PASSED: {len(all_frontend)} frontend requirements verified")
```

**Pass Criteria**: 0 UI gaps. Mọi element trong contract đều có mặt trong JSX source.

---

### 🔧 LAYER 10: FULL REGRESSION GUARD

**Mục đích**: Đảm bảo sprint mới không làm hỏng các tính năng cũ.
```bash
python -m pytest tests/ -v --tb=short -k "not slow"
```
**Pass Criteria**: 100% Core Regression Tests PASSED, 0 regression.

---

## 📊 BẢNG TỔNG HỢP SCORECARD BẮT BUỘC (v4.0)

```markdown
# 🛡️ QA PRO REPORT v4.0 — [Project] [Sprint]
📅 Thời gian: [ISO Timestamp]
🔬 Scope: [Module A, Module B]
📄 Contract: docs/planning/requirement-contract.json — [N] features, [M] ACs

| Layer | Nội Dung Kiểm Tra | Status | Bằng Chứng Thực Thi |
|:---|:---|:---:|:---|
| **L0** | Reality Audit (Code thật + 5 Invariants) | ✅/❌ | Trích xuất dòng X-Y, invariants OK/FAIL |
| **L1** | Contract Source Verification | ✅/❌ | requirement-contract.json: N features, M ACs |
| **L2** | Environment & py_compile | ✅/❌ | exit 0 / SyntaxError at line X |
| **L3** | Security & Payload Guard | ✅/❌ | Payload < 50MB, 0 secrets |
| **L4** | Unit & Negative Path | ✅/❌ | X/X passed (negative cases included) |
| **L5** | Interface Contract Testing | ✅/❌ | Schema parity OK / mismatch at field Y |
| **L6** | End-to-End Smoke Test | ✅/❌ | Pipeline data thật 0 exception |
| **L7** | Performance SLA | ✅/❌ | Median = Xms < Target Yms |
| **L8** | 3-Tier Feature Compliance | ✅/❌ | M/M ACs passed (Backend+API+Frontend) |
| **L9** | UI DOM Compliance Audit | ✅/❌ | 0 UI gaps / N elements missing |
| **L10** | Regression Guard | ✅/❌ | N tests passed, 0 regression |

### 🎯 KẾT LUẬN
- **Verdict**: ✅ QA PASSED / ❌ QA FAILED
- **Gap Summary**: [Liệt kê AC IDs còn thiếu nếu có]
- **Confidence Level**: 100% (Contract-Driven Evidence)
```

---

## 🚨 QUY TẮC XỬ LÝ KHI LAYER 8 PHÁT HIỆN GAP

Khi Layer 8 phát hiện AC chưa đủ 3 tầng, AI **KHÔNG được** tự sửa ngay. AI phải:

1. **Báo cáo rõ ràng** theo format:
   ```
   ❌ FEATURE INCOMPLETE: [FEAT-ID] — [Feature Name]
   ├── AC-001: [desc] → Backend ✅ | API ✅ | Frontend ❌ (thiếu toggle cloud_train.enabled)
   ├── AC-002: [desc] → Backend ❌ (thiếu cloud_train block trong config) | API ⏭️ | Frontend ❌
   └── Cần implement: [liệt kê cụ thể]
   ```
2. **Hỏi User** muốn implement tiếp hay tạo plan riêng cho các gaps.
3. **Cập nhật `.brain`** ghi lại tình trạng Sprint QA Score.