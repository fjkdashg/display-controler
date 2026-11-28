"""生成回放用样本：模拟一次真实旋转（0 → 90 → 180 → 270 → 0），含过渡抖动。"""
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "..", "host", "sample.jsonl")

seq = 0
t = 0
rows = []


def emit(deg, stable, n):
    global seq, t
    for _ in range(n):
        seq += 1
        t += 50
        rows.append({"t": t, "seq": seq, "deg": deg, "q": deg // 90,
                     "stable": 1 if stable else 0, "ang": float(deg),
                     "gx": 0.0, "gy": -1.0, "gz": 0.0})


emit(0, True, 12)        # 正向静止
emit(0, False, 6)        # 开始转，状态不稳
emit(90, False, 6)
emit(90, True, 14)       # 稳定在 90，应触发一次
emit(90, True, 10)       # 保持，不应重复触发
emit(0, False, 6)
emit(0, True, 14)        # 回到正向
emit(180, False, 6)
emit(180, True, 14)
emit(270, False, 6)
emit(270, True, 60)      # 持续足够久，用于验证「冷却挂起后补执行」

with open(OUT, "w", encoding="utf-8") as f:
    for r in rows:
        f.write(json.dumps(r, ensure_ascii=False) + "\n")
print(f"wrote {len(rows)} rows -> {os.path.abspath(OUT)}")
