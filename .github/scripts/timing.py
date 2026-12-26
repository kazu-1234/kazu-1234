"""公開リポジトリの記録から、言語ごとの月別の波形(timing-*.svg)を描き直す。"""
import datetime
import json
import os
import re
import subprocess
import sys
import tempfile
import urllib.request

# ---- 調整用の値 ----
USER = "kazu-1234"
SKIP = {"kazu-1234"}          # 数えないリポジトリ(このリポジトリ自身)
MONTHS = 12                   # 表示する月の数
LATE_DAYS = 15                # この日数だけ前の月を最後の月にする(1日に動くと先月までになる)
LANGS = {                     # 表示する言語と、その言語とみなす拡張子
    "C++": {"cpp", "h", "hpp", "c", "ino"},
    "C#": {"cs", "xaml"},
    "Python": {"py"},
    "Kotlin": {"kt", "kts"},
}
WIDTH, TOP, ROW, AMP = 1200, 70, 100, 48     # 全体の幅・1行目の位置・行の間隔・波の高さ
NAME_X, WAVE_X, MONTH_W = 212, 250, 76       # 言語名の右端・波の左端・1か月の幅
NAME_SIZE, MONTH_SIZE = 47, 28               # 文字の大きさ
LINE, LINE_ON = 5, 6                         # 線の太さ(ふだん・使った月)
COLORS = {                    # 背景・文字と使った月・月の数字・線
    "dark": ("#0d1117", "#f0f6fc", "#9198a1", "#6e7681"),
    "light": ("#ffffff", "#1f2328", "#59636e", "#818b98"),
}
# --------------------

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
with open(os.path.join(HERE, "glyphs.json"), encoding="utf-8") as fp:
    FONT = json.load(fp)


def month_list(today):
    """最後の月までの MONTHS か月を、古い順に (年, 月) で返す。"""
    last = today - datetime.timedelta(days=LATE_DAYS)
    n = last.year * 12 + last.month - 1
    return [(m // 12, m % 12 + 1) for m in range(n - MONTHS + 1, n + 1)]


def list_repos():
    """公開リポジトリの名前を集める。フォークは自分の作品ではないので外す。"""
    names, page = [], 1
    while True:
        url = f"https://api.github.com/users/{USER}/repos?type=owner&per_page=100&page={page}"
        req = urllib.request.Request(url, headers={"Accept": "application/vnd.github+json"})
        if os.environ.get("GITHUB_TOKEN"):
            req.add_header("Authorization", "Bearer " + os.environ["GITHUB_TOKEN"])
        with urllib.request.urlopen(req, timeout=30) as res:
            data = json.load(res)
        names += [r["name"] for r in data
                  if not r["fork"] and not r["private"] and r["name"] not in SKIP]
        if len(data) < 100:
            return names
        page += 1


def read_usage(names):
    """各リポジトリの履歴から、言語ごとに更新のあった月を集める。"""
    used = {lang: set() for lang in LANGS}
    with tempfile.TemporaryDirectory() as tmp:
        for name in names:
            path = os.path.join(tmp, name)
            # ファイルの中身は使わないので、履歴だけを取って軽くする
            subprocess.run(["git", "clone", "-q", "--bare", "--filter=blob:none",
                            f"https://github.com/{USER}/{name}.git", path], check=True)
            if not subprocess.run(["git", "-C", path, "rev-list", "-n1", "--all"],
                                  capture_output=True, text=True, check=True).stdout.strip():
                continue  # まだ何も入っていないリポジトリ
            # -z で区切ると、日本語のファイル名もそのまま読める
            log = subprocess.run(["git", "-C", path, "log", "-z", "--name-only", "--no-renames",
                                  "--format=%x01%ad%x01", "--date=format:%Y-%m"],
                                 capture_output=True, check=True).stdout.decode("utf-8", "replace")
            parts = log.split("\x01")[1:]
            for date, files in zip(parts[::2], parts[1::2]):
                year, month = map(int, date.split("-"))
                exts = {f.strip().rsplit(".", 1)[-1].lower() for f in files.split("\0") if "." in f}
                for lang, targets in LANGS.items():
                    if exts & targets:
                        used[lang].add((year, month))
    return used


def text(s, size, color, x, y, anchor):
    """文字を線の形で描く。見る人の環境にフォントがなくても同じ形になる。"""
    k, adv, out = size / FONT["units"], 0, ""
    for ch in s:
        width, d = FONT["glyphs"][ch]
        out += f'<path transform="translate({adv})" d="{d}"/>'
        adv += width
    left = {"right": -adv, "middle": -adv / 2}[anchor]
    return (f'<g fill="{color}" transform="translate({x} {y}) scale({k:.5f} {-k:.5f}) '
            f'translate({left} {-FONT["cap"] / 2})">{out}</g>')


def draw(mode, months, used):
    bg, fg, sub, line = COLORS[mode]
    label_y = TOP + ROW * len(LANGS) - 15
    height = TOP + ROW * len(LANGS) + 60
    out = [f'<rect width="{WIDTH}" height="{height}" fill="{bg}"/>']
    for row, lang in enumerate(LANGS):
        y = TOP + row * ROW
        low, high = y + AMP / 2, y - AMP / 2
        on = [m in used[lang] for m in months]
        out.append(text(lang, NAME_SIZE, fg, NAME_X, y, "right"))
        d = f"M{WAVE_X} {high if on[0] else low}"
        for i, flag in enumerate(on):
            d += f" V{high if flag else low} H{WAVE_X + (i + 1) * MONTH_W}"
        out.append(f'<path d="{d}" fill="none" stroke="{line}" stroke-width="{LINE}" stroke-linejoin="round"/>')
        for i, flag in enumerate(on):
            if flag:  # 使った月だけ明るい線を重ねる
                x = WAVE_X + i * MONTH_W
                out.append(f'<path d="M{x - LINE / 2} {high}H{x + MONTH_W + LINE / 2}" stroke="{fg}" stroke-width="{LINE_ON}"/>')
    # 左の年は、一番左の月の年
    out.append(text(str(months[0][0]), MONTH_SIZE, sub, NAME_X, label_y, "right"))
    for i, (_, month) in enumerate(months):
        out.append(text(str(month), MONTH_SIZE, sub, WAVE_X + (i + 0.5) * MONTH_W, label_y, "middle"))
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {WIDTH} {height}" '
            f'width="{WIDTH}" height="{height}">{"".join(out)}</svg>')


def write(name, body):
    with open(os.path.join(ROOT, name), "w", encoding="utf-8", newline="\n") as fp:
        fp.write(body)


def main():
    names = list_repos()
    if not names:
        sys.exit("リポジトリが1つも見つからないため、絵は変えません")
    used = read_usage(names)
    months = month_list(datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9))).date())
    if not any(m in used[lang] for lang in LANGS for m in months):
        sys.exit("更新の記録が1つもないため、絵は変えません")
    for mode in COLORS:
        write(f"timing-{mode}.svg", draw(mode, months, used))
    # 画像が見えない人向けの説明文も、波形に合わせる
    (y1, m1), (y2, m2) = months[0], months[-1]
    detail = "、".join(
        f"{lang}: " + ("・".join(str(m[1]) for m in months if m in used[lang]) + "月"
                       if any(m in used[lang] for m in months) else "なし")
        for lang in LANGS)
    with open(os.path.join(ROOT, "README.md"), encoding="utf-8") as fp:
        readme = fp.read()
    alt = f"{y1}年{m1}月から{y2}年{m2}月に、各言語のコードを更新した月。{detail}"
    write("README.md", re.sub(r'(<img src="timing-light\.svg" alt=")[^"]*', lambda m: m[1] + alt, readme))


if __name__ == "__main__":
    main()
