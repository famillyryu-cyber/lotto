"""로또 번호 추첨기 (Streamlit). 비공식 도구이며 당첨 확률을 높이지 않음."""
import json
import random
import urllib.request
from datetime import date, timedelta
from pathlib import Path

import streamlit as st

URL = "https://raw.githubusercontent.com/smok95/lotto/main/results/all.json"
LOCAL = Path(__file__).with_name("draws.json")
RNG = random.SystemRandom()
RANGES = {"최근 10회": 10, "최근 30회": 30, "최근 50회": 50, "최근 100회": 100, "전체": 0}
MODES = {
    "중간값": "합계 128~148, 홀수 3개·짝수 3개, 번호대 4가지, 끝수 5가지, 연속번호 1쌍, "
             "직전 회차와 1개 일치, 2회 전과 1개 일치. 분석 범위와 쏠림 방지는 적용하지 않음.",
    "혼합": "출현 횟수와 미출현 기간을 반반 반영함.",
    "자주 나온 번호": "분석 범위에서 많이 나온 번호일수록 최대 4배 잘 뽑힘.",
    "오래 안 나온 번호": "마지막 출현이 오래된 번호일수록 최대 4배 잘 뽑힘. 분석 범위와 무관함.",
    "무작위": "모든 번호가 같은 확률로 뽑힘.",
}


@st.cache_data(ttl=3600, show_spinner="당첨번호를 불러오는 중")
def load():
    """반환: (회차별 [번호 6개, 보너스], 온라인 자료 여부)"""
    local = json.loads(LOCAL.read_text(encoding="utf-8"))
    try:
        with urllib.request.urlopen(URL, timeout=15) as r:
            raw = json.load(r)
        rows = [sorted(d["numbers"]) + [d["bonus_no"]] for d in raw]
        ok = len(rows) >= len(local) and all(
            d["draw_no"] == i and len(set(n)) == 7 and all(1 <= x <= 45 for x in n)
            for i, (d, n) in enumerate(zip(raw, rows), 1)
        )
        if ok:
            return rows, True
    except Exception:
        pass
    return local, False


def draw_date(no):
    return date(2002, 12, 7) + timedelta(weeks=no - 1)


def analyze(draws, n):
    cnt, gap = [0] * 46, [len(draws)] * 46
    for d in draws[-n:] if n else draws:
        for x in d[:6]:
            cnt[x] += 1
    for k, d in enumerate(draws):
        for x in d[:6]:
            gap[x] = len(draws) - 1 - k
    return cnt, gap


def weights(cnt, gap, mode):
    lo, hi, mg = min(cnt[1:]), max(cnt[1:]), max(gap[1:]) or 1
    w = [0.0]
    for i in range(1, 46):
        h = 1 + 3 * ((cnt[i] - lo) / (hi - lo) if hi > lo else 0)
        c = 1 + 3 * gap[i] / mg
        w.append({"자주 나온 번호": h, "오래 안 나온 번호": c, "혼합": (h + c) / 2}.get(mode, 1.0))
    return w


def pick(w, fixed, pool):
    out, p = list(fixed), list(pool)
    while len(out) < 6:
        x = RNG.choices(p, [w[i] for i in p])[0]
        p.remove(x)
        out.append(x)
    return tuple(sorted(out))


def odd(g):
    return sum(x % 2 for x in g)


def misses(g, draws, mode, even):
    """충족하지 못한 조건 수"""
    if mode == "중간값":
        return [
            128 <= sum(g) <= 148,
            odd(g) == 3,
            len({(x - 1) // 10 for x in g}) == 4,
            len({x % 10 for x in g}) == 5,
            sum(b - a == 1 for a, b in zip(g, g[1:])) == 1,
            len(set(g) & set(draws[-1][:6])) == 1,
            len(set(g) & set(draws[-2][:6])) == 1,
        ].count(False)
    if not even:
        return 0
    return [
        100 <= sum(g) <= 175,
        2 <= odd(g) <= 4,
        not any(c - a == 2 for a, c in zip(g, g[2:])),
    ].count(False)


def generate(draws, mode, rng, even, count, fixed, banned):
    w = weights(*analyze(draws, rng), mode)
    pool = [i for i in range(1, 46) if i not in fixed and i not in banned]
    seen = {tuple(d[:6]) for d in draws}  # 역대 1등 조합 제외
    best = []
    for _ in range(40000):
        if len(best) == count and best[-1][0] == 0:
            break
        g = pick(w, fixed, pool)
        if g in seen:
            continue
        m = misses(g, draws, mode, even)
        if len(best) == count and m >= best[-1][0]:
            continue
        seen.add(g)
        best = sorted(best + [(m, g)], key=lambda x: x[0])[:count]
    return best


def balls(nums):
    colors = ["#fbc400", "#69c8f2", "#ff7d7d", "#b9b9b9", "#b0d840"]
    return "".join(
        f'<span style="display:inline-flex;align-items:center;justify-content:center;width:40px;height:40px;'
        f'margin:2px;border-radius:50%;font-weight:700;color:#1c1a14;background:{colors[(n - 1) // 10]}">{n}</span>'
        for n in nums
    )


st.set_page_config(page_title="로또 번호 추첨기", page_icon="🎱")
draws, online = load()
last = len(draws)

st.title("로또 번호 추첨기")
st.write(f"제{last}회({draw_date(last):%Y. %m. %d.})까지 분석함. 제{last + 1}회 추천번호.")
if not online:
    st.warning("최신 자료를 불러오지 못해 저장된 자료를 사용함.")

with st.sidebar:
    st.header("추첨 기준")
    mode = st.radio("추첨 방식", list(MODES))
    st.caption(MODES[mode])
    rng_name = st.selectbox("분석 범위", list(RANGES), index=2)
    even = st.checkbox("쏠림 방지", True, disabled=mode == "중간값",
                       help="합계 100~175, 홀수 2~4개, 3연속 번호 없음")
    count = st.select_slider("게임 수", [1, 3, 5, 10], 5)
    fixed = st.multiselect("고정 번호(최대 5개)", range(1, 46), max_selections=5)
    banned = st.multiselect("제외 번호(최대 30개)", [i for i in range(1, 46) if i not in fixed], max_selections=30)

if st.button("번호 추첨", type="primary") or "games" not in st.session_state:
    st.session_state.games = generate(draws, mode, RANGES[rng_name], even, count, fixed, banned)

games = st.session_state.games
for i, (_, g) in enumerate(games):
    st.markdown(f"**{chr(65 + i)}** {balls(g)} <small>합계 {sum(g)}, 홀 {odd(g)} 짝 {6 - odd(g)}</small>",
                unsafe_allow_html=True)
if any(m for m, _ in games):
    st.info("고정·제외 조건 때문에 일부 게임은 기준에 가장 가까운 조합으로 대신함.")
with st.expander("결과 복사"):
    st.code("\n".join(f"{chr(65 + i)}: " + ", ".join(map(str, g)) for i, (_, g) in enumerate(games)), language=None)

st.subheader("번호별 분석")
cnt, gap = analyze(draws, RANGES[rng_name])
st.caption(f"{rng_name} 출현 횟수. 보너스 번호 제외.")
st.bar_chart({"번호": list(range(1, 46)), "출현 횟수": cnt[1:]}, x="번호", y="출현 횟수")
with st.expander("표로 보기"):
    st.dataframe([{"번호": i, "출현 횟수": cnt[i], "미출현 회차": gap[i]} for i in range(1, 46)], hide_index=True)

st.subheader("최근 당첨번호")
for no in range(last, last - 5, -1):
    d = draws[no - 1]
    st.markdown(f"**{no}회** {balls(d[:6])} 보너스 {balls(d[6:])}", unsafe_allow_html=True)

st.caption("분석 추첨은 당첨 확률을 높이지 않음. 1등 확률은 어떤 조합이든 1/8,145,060로 같음. "
           "동행복권과 무관한 비공식 도구이며, 자료 출처는 GitHub smok95/lotto임. 만 19세 미만은 복권을 구매할 수 없음.")
