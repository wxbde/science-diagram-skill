#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""science-diagram-skill 公共工具：依赖检测、文件哈希、JSON 读写、日志、文本归一。

所有脚本共享本模块，保证版本记录、路径处理和错误格式一致。
本文件为纯文本源码，随提交包交付。
"""
from __future__ import annotations

import hashlib
import json
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional


def ensure_dir(path: str | Path) -> Path:
    p = Path(path)
    p.mkdir(parents=True, exist_ok=True)
    return p


def sha256_file(path: str | Path) -> str:
    p = Path(path)
    h = hashlib.sha256()
    with p.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def read_json(path: str | Path, default: Any = None) -> Any:
    p = Path(path)
    if not p.exists():
        if default is not None:
            return default
        raise FileNotFoundError("找不到 JSON 文件：%s" % p)
    with p.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def write_json(path: str | Path, data: Any) -> Path:
    p = Path(path)
    ensure_dir(p.parent)
    with p.open("w", encoding="utf-8", newline="\n") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
    return p


def write_text(path: str | Path, text: str) -> Path:
    p = Path(path)
    ensure_dir(p.parent)
    with p.open("w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)
    return p


def read_text(path: str | Path) -> str:
    p = Path(path)
    if p.suffix.lower() == ".pdf":
        # 优先 PyMuPDF；缺失时回退 pdftotext（平台提供 pdf-text-tool，本机有 pdftotext）
        fitz, _ = get_pymupdf()
        if fitz is not None:
            try:
                doc = fitz.open(str(p))
                text = "\n".join(page.get_text() for page in doc)
                doc.close()
                return text
            except Exception:  # noqa: BLE001
                pass
        import subprocess
        try:
            r = subprocess.run(["pdftotext", str(p), "-"], capture_output=True, text=True, timeout=120)
            if r.returncode == 0 and (r.stdout or "").strip():
                return r.stdout
        except Exception:  # noqa: BLE001
            pass
        raise RuntimeError("无法解析 PDF（缺 PyMuPDF 与 pdftotext）：%s" % p)
    return p.read_text(encoding="utf-8", errors="replace")


def utc_now() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def optional_import(module_name: str):
    try:
        return __import__(module_name), None
    except Exception as exc:  # noqa: BLE001
        return None, "%s: %s" % (module_name, exc)


def get_pymupdf():
    error = "未安装 PyMuPDF"
    for name in ("pymupdf", "fitz"):
        module, error = optional_import(name)
        if module is not None:
            return module, None
    return None, error


class RunLogger:
    """同时写入控制台与 run.log，记录阶段耗时与状态。"""

    def __init__(self, log_path: str | Path):
        self.path = Path(log_path)
        ensure_dir(self.path.parent)
        self._lines: List[str] = []
        self._stage_start: Optional[float] = None
        self.info("run logger initialized: %s" % self.path)

    def _emit(self, level: str, message: str) -> None:
        line = "[%s] %-5s %s" % (utc_now(), level, message)
        self._lines.append(line)
        try:
            print(line, flush=True)
        except UnicodeEncodeError:
            print(line.encode("ascii", "replace").decode("ascii"), flush=True)
        with self.path.open("a", encoding="utf-8", newline="\n") as fh:
            fh.write(line + "\n")

    def info(self, message: str) -> None:
        self._emit("INFO", message)

    def warn(self, message: str) -> None:
        self._emit("WARN", message)

    def error(self, message: str) -> None:
        self._emit("ERROR", message)

    def stage(self, name: str) -> None:
        if self._stage_start is not None:
            self.info("stage done in %.2fs" % (time.time() - self._stage_start))
        self.info("=== stage: %s ===" % name)
        self._stage_start = time.time()

    def finish(self) -> None:
        if self._stage_start is not None:
            self.info("stage done in %.2fs" % (time.time() - self._stage_start))
            self._stage_start = None


# ---------------------------------------------------------------------------
# 文本归一：基因/蛋白/物种前缀/同义名
# ---------------------------------------------------------------------------
def slugify(text: str, max_len: int = 48) -> str:
    s = re.sub(r"[^\w\u4e00-\u9fff]+", "_", str(text)).strip("_")
    return (s[:max_len] or "item")


def split_sentences(text: str) -> List[str]:
    """按中英文句末标点切句，保留标点（中文标点后无空格也切）。"""
    normalized = re.sub(r"\s+", " ", text).strip()
    parts = re.split(r"(?<=[。！？；])|(?<=[!?;])\s+|(?<=\.)\s+", normalized)
    return [p.strip() for p in parts if p.strip()]


def guess_kind(name: str) -> str:
    """从名称形态粗判实体类型（供人工/Agent 复核，不作最终断言）。

    - 生物：复合物/complex→complex；细胞系→cell_type；区室词→compartment；
      全大写字母数字→gene；首字母大写其余小写→protein
    - 通用示意图：决策/判定→decision；阶段→stage；步骤→step；流程/过程→process；
      任务→task；模块/组件→component；材料/试剂/样本→material；
      输入→input；输出/结果/产物→output；方法/技术→method
    - 其余 → protein（保守默认，需人工确认）
    """
    s = str(name).strip()
    low = s.lower()
    # 生物专用
    if any(k in low for k in ("complex", "复合物", "复合体")):
        return "complex"
    if any(k in low for k in ("细胞系", "cell line", "t细胞", "b细胞", "巨噬细胞")):
        return "cell_type"
    if any(k in low and len(s) <= 8 for k in ("细胞质", "细胞核", "细胞膜", "线粒体", "胞外", "胞内")):
        return "compartment"
    # 通用示意图
    if any(k in low for k in ("决策", "判断", "判定", "是否", "分支", "decision")):
        return "decision"
    if any(k in low for k in ("阶段", "phase", "stage")):
        return "stage"
    if any(k in low for k in ("步骤", "step")):
        return "step"
    if any(k in low for k in ("流程", "过程", "process", "pipeline", "workflow")):
        return "process"
    if any(k in low for k in ("任务", "task", "activity")):
        return "task"
    if any(k in low for k in ("模块", "组件", "部件", "module", "component")):
        return "component"
    if any(k in low for k in ("材料", "试剂", "样本", "样品", "material", "reagent", "sample")):
        return "material"
    if any(k in low for k in ("输入", "input")):
        return "input"
    if any(k in low for k in ("输出", "结果", "产物", "output", "result", "artifact")):
        return "output"
    if any(k in low for k in ("方法", "技术", "method", "technique", "protocol")):
        return "method"
    if any(k in low for k in ("因素", "变量", "构念", "指标", "因子", "factor", "construct", "variable")):
        return "factor"
    # 生物回退
    if re.fullmatch(r"[A-Z][A-Z0-9\-]*", s) and len(s) >= 2:
        return "gene"
    if re.match(r"^[A-Z][a-z0-9]+$", s):
        return "protein"
    return "protein"


def species_prefix(name: str) -> Optional[str]:
    """识别 hsa:/mmu:/mMu 等物种前缀，返回规范前缀。"""
    m = re.match(r"^(hsa|mmu|rno|dre|cel|dme|sce|spo):", str(name), re.I)
    return m.group(1).lower() if m else None


def strip_species(name: str) -> str:
    return re.sub(r"^(hsa|mmu|rno|dre|cel|dme|sce|spo):", "", str(name), flags=re.I).strip()


def normalize_label(name: str) -> str:
    """去掉物种前缀并规整空白，作为图面显示名候选。"""
    return strip_species(name)
