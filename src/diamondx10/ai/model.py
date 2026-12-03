"""Mo hinh GRU hoc ket qua lenh offline cua dx10 (ai/model.py).

VAI TRO (user chot 2026-11-27): mo hinh nay KHONG phai bo tao tin
hieu doc lap — no la mo hinh CHINH THAM SO TA tu log. No hoc anh xa
(context thi truong + tham so TA) -> ket qua lenh, de tra loi "voi
tham so nay trong context nay, xac suat thang la bao nhieu".
Tham so duoc chinh di qua duong de xuat ta-review (kiem chung OOS,
KHONG BAO GIO tu ap); mo hinh khong thay the mo hinh TA quy tac
hay cac gate cung.

Kien truc (tu chon theo nghien cuu da verify 2026-11-27 — KHONG
vendor bat ky thu vien nao; chi tham chieu):
  - GRU (Cho et al. 2014): plain GRU 2 lop, hidden 64, dropout 0.2,
    Linear head -> 3 logits. Bat dau bang GRU don gian; LSTM-FCN
    (Karim et al. 2017, 2019) va InceptionTime (Fawaz et al. 2019)
    la duong nang cap da ghi nhan neu GRU underfit.
  - Lua chon PHUONG SAI THAP (2026-12-02, vi GRU nhay 29,5–47,8%
    OOS qua 6 lan train): "linear" — hoi quy logistic da thuc
    tren 61 feature chuan hoa o buoc cuoi cua so; "mlp" — 1 hidden
    layer (64, ReLU, dropout) tren cung vector. Cung input/output
    nhu GRU (logits (batch, 3)) nen dung chung pipeline train /
    sweep / gate; chon qua ModelConfig.model_kind / ai-train
    --model. GRU van la mac dinh.
  - Dau vao: cua so 32 hang lien tiep (seq_len=32), moi hang =
    48 feature context thi truong (features.py, version 4) + 13
    feature tham so TA (ai/params.py, PARAM_FEATURE_NAMES) = 61 cot.
    Tham so vao mo hinh theo 2 duong: gian tiep qua cac cot chi bao
    (SMA/RSI/ATR/ADX tinh theo tham so ung vien) va truc tiep qua
    vector tham so chuan hoa — nho vay mo hinh moi hoc duoc anh
    huong rieng cua tham so len ket qua.
  - Dau ra: logits (batch, 3), 3 lop ket qua TP/SL-first
    (dataset.py, LABEL_NAMES_TP_SL): ["sl_first", "timeout",
    "tp_first"] (0 = SL cham truoc / thua, 1 = timeout, 2 = TP cham
    truoc / thang — dieu kien theo huong cua mau, meta["direction"]).
    Che do label "direction" (["down", "flat", "up"]) van ho tro
    qua ModelConfig.label_mode, nhung KHONG phai che do chinh.
  - KHONG co head du doan huong rieng: head tp_first theo huong
    mau da du de xep hang ung vien tham so (tune.py); them head
    huong chi trung lap viec cua quy tac TA.

Luu / tai (weights-only, KHONG BAO GIO pickle ca object model):
  - <SYMBOL>.pt: torch.save(state_dict) thuan.
  - <SYMBOL>.json (sidecar): {symbol, label_mode, classes,
    feature_version, feature_names, param_feature_names,
    param_feature_version, mean, std, seq_len, trained_at,
    bars_used, walkforward_metrics, torch_version}.
  - load() doc sidecar truoc, dung no de dung lai mo hinh
    (hyperparams + kiem tra feature version), roi moi
    load_state_dict(..., map_location="cpu", weights_only=True).

Torch la phu thuoc TUY CHON (khong co trong requirements.txt):
import module nay LUON an toan khi chua cai torch; chi khi dung
mo hinh (build / train / load / predict) moi bao loi sach ten
`ai-setup` (chay `python -m diamondx10 ai-setup` de cai).
"""
import importlib.util
import json
import os
import subprocess
import sys
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_MODELS_DIR = REPO_ROOT / "data" / "ai-models"

# Lop mac dinh = nhan TP/SL-first cua dataset.py (che do mac dinh
# cua build_dataset). Che do "direction" dung ["down", "flat", "up"].
DEFAULT_CLASSES_TP_SL = ("sl_first", "timeout", "tp_first")
DEFAULT_CLASSES_DIRECTION = ("down", "flat", "up")
DEFAULT_SEQ_LEN = 32


class TorchNotAvailable(RuntimeError):
    """Torch chua cai — bao loi sach, huong ve `ai-setup`."""


class ModelLoadError(ValueError):
    """File weights / sidecar hong hoac khong khop — ghi ro ten file."""


def _torch_import_error():
    """Thong bao loi chuan khi torch thieu (dung o moi cho)."""
    return ("torch chua cai — mo hinh AI can torch CPU. Chay: "
            "python -m diamondx10 ai-setup  (cai torch CPU + numpy + "
            "pandas, ~250MB, chi 1 lan, khong nam trong requirements.txt)")


def require_torch():
    """Import torch (lazy); raise TorchNotAvailable ten `ai-setup`
    neu chua cai. Dung o dau moi ham can torch, KHONG o top-level
    module — de phan con lai cua dx10 khong vo vi thieu torch."""
    try:
        import torch  # noqa: PLC0415 — lazy import co chu y
    except ImportError:
        raise TorchNotAvailable(_torch_import_error()) from None
    return torch


def is_torch_ready():
    """True neu goi `torch` import duoc (find_spec, khong import)."""
    return importlib.util.find_spec("torch") is not None


def install_torch(runner=None):
    """Cai torch CPU + numpy + pandas (lenh `ai-setup`).

    Giong install_playwright (muse_browser.py): runner la ham nhan
    argv, tra object co .returncode (mac dinh subprocess.run) —
    diem tiem cho test. In canh bao kich thuoc truoc khi cai
    (wheel torch CPU ~200MB + numpy/pandas). Khong bao gio raise
    (OSError -> False). Tra True neu pip xong (returncode 0).
    """
    run = runner if runner is not None else subprocess.run
    print("Cai torch CPU + numpy + pandas cho mo hinh AI ...")
    print("CANH BAO: goi torch CPU ~200MB (+ numpy/pandas), tai ve "
          "1 lan, chi dung CPU — khong can GPU, khong nam trong "
          "requirements.txt, khong tu cai khi chay quickstart.")
    try:
        pip = run([sys.executable, "-m", "pip", "install", "torch",
                   "--index-url",
                   "https://download.pytorch.org/whl/cpu"])
        if pip.returncode == 0:
            # numpy/pandas KHONG co tren index PyTorch: --index-url o
            # tren thay the PyPI cho ca lenh nen pandas ve 0 version.
            # Cai rieng tu PyPI mac dinh.
            pip = run([sys.executable, "-m", "pip", "install",
                       "numpy", "pandas"])
    except OSError as exc:
        print(f"LOI: khong chay duoc pip: {exc}")
        print("Huong dan: cai Python 3.10+ roi chay lai "
              "python -m diamondx10 ai-setup")
        return False
    if pip.returncode != 0:
        print("LOI: pip install torch that bai (xem loi pip o tren).")
        print("Huong dan: kiem tra mang / dung luong trong, roi chay "
              "lai python -m diamondx10 ai-setup")
        return False
    print("OK: da cai torch CPU + numpy + pandas.")
    print("Buoc tiep theo: python -m diamondx10 ai-train --symbol "
          "EURUSD --days 90")
    return True


@dataclass
class ModelConfig:
    """Hyperparams nho cua mo hinh outcome (ghi vao sidecar JSON).

    model_kind: "gru" (mac dinh, GRU 2 lop) | "linear" (hoi quy
    logistic da thuc tren 61 feature chuan hoa o buoc cuoi) |
    "mlp" (1 hidden layer tren cung vector). Linear/MLP la lua
    chon phuong sai thap (2026-12-02) vi GRU nhay 29,5–47,8% OOS
    qua 6 lan train; cung input/output (logits (batch, 3)) nen
    dung chung pipeline train/sweep/gate.
    """
    n_features: int = 35
    hidden: int = 64
    layers: int = 2
    dropout: float = 0.2
    seq_len: int = DEFAULT_SEQ_LEN
    classes: tuple = field(default_factory=lambda: DEFAULT_CLASSES_TP_SL)
    label_mode: str = "tp_sl"
    model_kind: str = "gru"

    def to_dict(self):
        """Dict JSON-hoa duoc (classes ve list)."""
        return {"n_features": int(self.n_features),
                "hidden": int(self.hidden),
                "layers": int(self.layers),
                "dropout": float(self.dropout),
                "seq_len": int(self.seq_len),
                "classes": list(self.classes),
                "label_mode": self.label_mode,
                "model_kind": str(self.model_kind)}

    @classmethod
    def from_dict(cls, data):
        """Dung lai tu dict sidecar (thieu khoa thi dung mac dinh)."""
        data = dict(data or {})
        classes = tuple(data.get("classes") or DEFAULT_CLASSES_TP_SL)
        return cls(n_features=int(data.get("n_features", 35)),
                   hidden=int(data.get("hidden", 64)),
                   layers=int(data.get("layers", 2)),
                   dropout=float(data.get("dropout", 0.2)),
                   seq_len=int(data.get("seq_len", DEFAULT_SEQ_LEN)),
                   classes=classes,
                   label_mode=data.get("label_mode", "tp_sl"),
                   model_kind=str(data.get("model_kind") or "gru"))


MODEL_KINDS = ("gru", "linear", "mlp")


def _define_model_classes(torch):
    """3 lop mo hinh that — chi dinh nghia khi torch co san.

    Tat ca nhan x (batch, seq_len, n_features), tra logits
    (batch, 3). GRU dung hidden state buoc cuoi; linear/MLP dung
    vector feature CHUAN HOA o buoc cuoi cua so (x[:, -1, :]) —
    buoc cuoi la bar vao lenh (co day du context H1/peer/session).
    """
    class DirectionGRU(torch.nn.Module):
        """GRU 2 lop + Linear head -> 3 logits.

        forward(x) voi x (batch, seq_len, n_features) tra logits
        (batch, 3). Lay hidden state o buoc thoi gian CUOI (khong
        lay trung binh ca chuoi) roi qua head.
        """
        def __init__(self, config=None, **overrides):
            super().__init__()
            cfg = config or ModelConfig(**overrides)
            self.config = cfg
            # Dropout cua nn.GRU chi co tac dung khi layers > 1;
            # truyen 0 khi 1 lop de tranh warning cua PyTorch.
            gru_dropout = cfg.dropout if cfg.layers > 1 else 0.0
            self.gru = torch.nn.GRU(
                cfg.n_features, cfg.hidden, num_layers=cfg.layers,
                batch_first=True, dropout=gru_dropout)
            self.head = torch.nn.Linear(cfg.hidden, len(cfg.classes))

        def forward(self, x):
            _out, hidden = self.gru(x)
            last = hidden[-1]
            return self.head(last)

    class LinearOutcome(torch.nn.Module):
        """Hoi quy logistic da thuc (1 Linear) -> 3 logits.

        Phuong sai thap: khong co trang thai an, khong co
        phi tuyen — cung 1 bo du lieu + seed, ket qua it nhay
        hon GRU. Dung lam baseline vung chac truoc khi tin
        bat ky mo hinh phuc tap nao.
        """
        def __init__(self, config=None, **overrides):
            super().__init__()
            cfg = config or ModelConfig(**overrides)
            self.config = cfg
            self.head = torch.nn.Linear(cfg.n_features,
                                        len(cfg.classes))

        def forward(self, x):
            return self.head(x[:, -1, :])

    class MLPOutcome(torch.nn.Module):
        """MLP nho (1 hidden layer) -> 3 logits.

        Giua linear va GRU: them 1 phi tuyen (ReLU) de bat
        tuong tac don gian giua cac feature, van nhe (61x64 +
        64x3 tham so) va train bang phut tren CPU.
        """
        def __init__(self, config=None, **overrides):
            super().__init__()
            cfg = config or ModelConfig(**overrides)
            self.config = cfg
            self.net = torch.nn.Sequential(
                torch.nn.Linear(cfg.n_features, cfg.hidden),
                torch.nn.ReLU(),
                torch.nn.Dropout(cfg.dropout),
                torch.nn.Linear(cfg.hidden, len(cfg.classes)))

        def forward(self, x):
            return self.net(x[:, -1, :])

    return DirectionGRU, LinearOutcome, MLPOutcome


if importlib.util.find_spec("torch") is not None:
    import torch as _torch_mod  # noqa: F401 — chi de dinh nghia lop
    DirectionGRU, LinearOutcome, MLPOutcome = _define_model_classes(
        _torch_mod)
else:
    class _TorchMissingStub:  # noqa: D101 — cho giu khi chua cai torch
        """Cho giu: khoi tao bao loi sach ten `ai-setup`."""
        def __init__(self, *args, **kwargs):
            raise TorchNotAvailable(_torch_import_error())

    DirectionGRU = _TorchMissingStub  # type: ignore[assignment]
    LinearOutcome = _TorchMissingStub  # type: ignore[assignment]
    MLPOutcome = _TorchMissingStub  # type: ignore[assignment]


def build_model(config=None, **overrides):
    """Dung mo hinh theo ModelConfig.model_kind ("gru" | "linear" |
    "mlp"; mac dinh "gru"). Raise TorchNotAvailable neu chua cai
    torch, ValueError neu model_kind khong biet."""
    require_torch()
    cfg = config or ModelConfig(**overrides)
    kind = str(getattr(cfg, "model_kind", "gru") or "gru").lower()
    if kind == "gru":
        return DirectionGRU(cfg)
    if kind == "linear":
        return LinearOutcome(cfg)
    if kind == "mlp":
        return MLPOutcome(cfg)
    raise ValueError(
        f"model_kind khong biet: {kind!r} — dung 1 trong "
        f"{', '.join(MODEL_KINDS)} (xem ai-train --model)")


def _sidecar_defaults():
    """Khoa sidecar luon co (de load cu khong vo vi thieu khoa)."""
    return {"symbol": None, "label_mode": "tp_sl",
            "classes": list(DEFAULT_CLASSES_TP_SL),
            "feature_version": None, "feature_names": None,
            "param_feature_names": None, "param_feature_version": None,
            "mean": None, "std": None, "seq_len": DEFAULT_SEQ_LEN,
            "trained_at": None,
            "bars_used": None, "walkforward_metrics": None,
            "torch_version": None}


def save_model(model, config, sidecar, pt_path, json_path=None):
    """Luu weights + sidecar JSON.

    model: DirectionGRU da train (co .state_dict()). config:
    ModelConfig. sidecar: dict thong tin them (symbol, mean/std,
    metrics... — se gop voi khoa mac dinh + config + torch_version).
    pt_path: duong dan file .pt; json_path: file .json (mac dinh
    cung ten, doi duoi .json). Chi luu state_dict (weights-only),
    KHONG pickle ca object model. Tra (pt_path, json_path) dang
    Path. Raise TorchNotAvailable neu chua cai torch.
    """
    torch = require_torch()
    pt_path = Path(pt_path)
    json_path = (Path(json_path) if json_path is not None
                 else pt_path.with_suffix(".json"))
    pt_path.parent.mkdir(parents=True, exist_ok=True)
    json_path.parent.mkdir(parents=True, exist_ok=True)
    full = dict(_sidecar_defaults())
    full.update(dict(sidecar or {}))
    full.update(config.to_dict())
    full["trained_at"] = (full.get("trained_at")
                          or datetime.now(timezone.utc).isoformat())
    full["torch_version"] = torch.__version__
    torch.save(model.state_dict(), pt_path)
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(full, f, ensure_ascii=False, indent=2)
    return pt_path, json_path


def load_sidecar(json_path):
    """Doc sidecar JSON; loi doc / JSON hong -> ModelLoadError
    ghi ro ten file (khong can torch — doc duoc ca khi torch
    thieu, de lenh CLI bao loi som)."""
    json_path = Path(json_path)
    try:
        with open(json_path, encoding="utf-8") as f:
            data = json.load(f)
    except FileNotFoundError:
        raise ModelLoadError(
            f"Khong tim thay file sidecar mo hinh: {json_path} — "
            "train truoc (ai-train) roi tai lai.") from None
    except (OSError, ValueError) as exc:
        raise ModelLoadError(
            f"File sidecar mo hinh hong / khong doc duoc: {json_path} "
            f"({exc}) — xoa file va train lai (ai-train).") from None
    if not isinstance(data, dict):
        raise ModelLoadError(
            f"File sidecar mo hinh khong phai JSON object: {json_path} "
            "— xoa file va train lai (ai-train).")
    return data


def load_model(pt_path, json_path=None):
    """Tai mo hinh: doc sidecar -> dung lai model tu hyperparams
    trong do -> load_state_dict(weights_only=True, CPU).

    Kiem tra feature version / ten cot khop voi features.py hien
    tai (assert_feature_version) TRUOC khi dung weights. Loi file
    (thieu / hong / khong khop state_dict) -> ModelLoadError ghi
    ro ten file. Tra (model, sidecar_dict); model o che do eval().
    """
    pt_path = Path(pt_path)
    json_path = (Path(json_path) if json_path is not None
                 else pt_path.with_suffix(".json"))
    sidecar = load_sidecar(json_path)
    # Kiem tra feature version truoc khi dong den torch/weights.
    try:
        from .features import assert_feature_version
        assert_feature_version(sidecar.get("feature_version"),
                               sidecar.get("feature_names"))
    except ValueError as exc:
        raise ModelLoadError(
            f"Mo hinh {pt_path} khong dung duoc nua: {exc}") from None
    torch = require_torch()
    config = ModelConfig.from_dict(sidecar)
    # Dung lai dung loai mo hinh ghi trong sidecar (model_kind;
    # sidecar cu khong co khoa thi mac dinh "gru").
    model = build_model(config)
    try:
        state = torch.load(pt_path, map_location="cpu",
                           weights_only=True)
    except FileNotFoundError:
        raise ModelLoadError(
            f"Khong tim thay file weights mo hinh: {pt_path} — train "
            "truoc (ai-train) roi tai lai.") from None
    except Exception as exc:  # noqa: BLE001 — torch.load hong nhieu kieu
        raise ModelLoadError(
            f"File weights mo hinh hong / khong tai duoc: {pt_path} "
            f"({type(exc).__name__}: {exc}) — xoa file va train lai "
            "(ai-train).") from None
    try:
        model.load_state_dict(state)
    except Exception as exc:  # noqa: BLE001 — sai shape / thieu khoa
        raise ModelLoadError(
            f"Weights {pt_path} khong khop kien truc trong sidecar "
            f"{json_path} ({type(exc).__name__}: {exc}) — train lai "
            "(ai-train).") from None
    model.eval()
    return model, sidecar


def predict_logits(model, X):
    """Logits (n, 3) cho X dang list (n, seq_len, n_features).

    Khong doi grad (inference). Raise TorchNotAvailable neu chua
    cai torch. X co the la list thuan — khong can numpy.
    """
    torch = require_torch()
    tensor = torch.tensor(X, dtype=torch.float32)
    with torch.no_grad():
        return model(tensor)


def apply_temperature_to_probs(probs, temperature=1.0):
    """Hieu chuan 1 hang xac suat bang nhiet do T (thuan python).

    p_i^(1/T) roi chuan hoa tong = 1 — tuong duong voi
    softmax(logits / T). T = 1.0 thi giu nguyen; T > 1 lam phang
    (bot tu tin), T < 1 lam sac (tu tin hon). T <= 0 / None thi
    giu nguyen. Dung o live_hook (chi co probs, khong co logits).
    """
    try:
        temp = float(temperature) if temperature is not None else 1.0
    except (TypeError, ValueError):
        return [float(p) for p in probs]
    if temp <= 0 or temp == 1.0:
        return [float(p) for p in probs]
    inv = 1.0 / temp
    scaled = [max(0.0, float(p)) ** inv for p in probs]
    total = sum(scaled)
    if total <= 0:
        return [float(p) for p in probs]
    return [v / total for v in scaled]


def predict_proba(model, X, temperature=1.0):
    """Xac suat lop (n, 3) — softmax tren logits (tra list thuan,
    khong can numpy). temperature != 1.0 thi chia logits cho T
    truoc softmax (temperature scaling, hieu chuan sau train)."""
    torch = require_torch()
    logits = predict_logits(model, X)
    try:
        temp = float(temperature) if temperature is not None else 1.0
    except (TypeError, ValueError):
        temp = 1.0
    if temp <= 0:
        temp = 1.0
    probs = torch.softmax(logits / temp, dim=1)
    return probs.tolist()


def model_paths(symbol, models_dir=None):
    """(pt_path, json_path) cho 1 symbol trong thu muc model."""
    base = Path(models_dir) if models_dir is not None \
        else DEFAULT_MODELS_DIR
    return (base / f"{symbol}.pt", base / f"{symbol}.json")


def resolve_models_dir(cfg=None, models_dir=None):
    """Thu muc model: tham so truyen vao > config ai.models_dir >
    mac dinh data/ai-models (theo REPO_ROOT). Duong dan tuong doi
    hieu theo goc repo."""
    if models_dir is not None:
        return Path(models_dir)
    ai_cfg = (cfg or {}).get("ai") or {}
    configured = ai_cfg.get("models_dir")
    if configured:
        path = Path(configured)
        return path if path.is_absolute() else REPO_ROOT / path
    return DEFAULT_MODELS_DIR


# Symbol AI tap trung (quyet dinh cua Phu 2026-11-30, thu hep
# con 1 symbol — XAUUSD la symbol duy nhat model thang ro quy tac
# tren OOS v1 va loc tot tren v2): mac dinh khi config thieu hoac
# rong. --symbol van train/tune bat ky symbol nao khi chi dinh ro;
# --all chi chay cac symbol trong danh sach nay.
DEFAULT_AI_FOCUS_SYMBOLS = ("XAUUSD",)


def resolve_ai_symbols(cfg=None):
    """Danh sach symbol AI tap trung tu config ai.symbols.

    Tra list chu hoa, giu thu tu, loai trung. Thieu / rong / sai
    kieu thi tra mac dinh DEFAULT_AI_FOCUS_SYMBOLS. Chuoi don
    thi hieu la 1 symbol."""
    ai_cfg = (cfg or {}).get("ai") or {}
    configured = ai_cfg.get("symbols")
    if isinstance(configured, str):
        configured = [configured]
    if not isinstance(configured, (list, tuple)):
        return list(DEFAULT_AI_FOCUS_SYMBOLS)
    seen = []
    for item in configured:
        if not isinstance(item, str) or not item.strip():
            continue
        name = item.strip().upper()
        if name not in seen:
            seen.append(name)
    return seen or list(DEFAULT_AI_FOCUS_SYMBOLS)


def resolve_ai_block_symbols(cfg=None):
    """Symbol duoc phep chan AI (ai.block_symbols).

    Tra None khi config thieu / khong phai list = chan ap cho MOI
    symbol (hanh vi cu, giu tuong thich). Tra list (ke ca rong =
    khong chan symbol nao) khi cau hinh ro."""
    ai_cfg = (cfg or {}).get("ai") or {}
    configured = ai_cfg.get("block_symbols")
    if not isinstance(configured, (list, tuple)):
        return None
    seen = []
    for item in configured:
        if not isinstance(item, str) or not item.strip():
            continue
        name = item.strip().upper()
        if name not in seen:
            seen.append(name)
    return seen
