(function () {
  const G = GS, $ = G.$, S = window.SIGNAL_STORIES, R = window.SIGNAL_RESEARCH, T = window.SIGNAL_TODAY;
  G.nav("stories");
  const st = { tag: "all" };
  const KEY_LINK = {
    primary: ["lab.html", "SIGNAL LAB에서 1차 검정 보기 →"],
    measures: ["lab.html", "SIGNAL LAB에서 산식 비교 보기 →"],
    years: ["lab.html", "SIGNAL LAB에서 연도별 추세 보기 →"],
    periods: ["lab.html", "SIGNAL LAB에서 동학개미 전후 보기 →"],
    conditions: ["war.html", "GAEMI WAR에서 36개 조건 보기 →"],
    war: ["war.html", "GAEMI WAR에서 수급 대결 보기 →"],
    dipchase: ["trap.html", "GAEMI TRAP에서 급락·급등 패턴 보기 →"],
    recent: ["index.html", "오늘의 신호에서 최근 성적 보기 →"],
    gauge: ["index.html", "오늘의 신호에서 수급 온도계 보기 →"],
  };

  function draw() {
    const items = (S && S.stories) || [];
    const filtered = st.tag === "all" ? items : items.filter((x) => x.tag === st.tag);
    if (!filtered.length) {
      $("#stList").innerHTML = `<div class="card"><div class="note">표시할 스토리가 없습니다.</div></div>`;
      return;
    }
    $("#stList").innerHTML = filtered.map((x) => {
      const link = KEY_LINK[x.key];
      const paras = (x.body || []).map((p) => `<p>${G.esc(p)}</p>`).join("");
      return `<article class="story">
        <div class="tag">${G.esc(x.tag)}</div>
        <h3>${G.esc(x.title)}</h3>
        ${paras}
        <dl>
          <dt>기간</dt><dd>${G.esc(x.period || "–")}</dd>
          <dt>표본</dt><dd>${G.esc(x.n || "–")}</dd>
          <dt>데이터 출처</dt><dd>${G.esc(x.data || "–")}</dd>
          <dt>산식·방법</dt><dd>${G.esc(x.formula || "–")}</dd>
          <dt>한계</dt><dd>${G.esc(x.limits || "–")}</dd>
        </dl>
        ${link ? `<div style="margin-top:8px;font-size:13px"><a href="${link[0]}">${link[1]}</a></div>` : ""}
      </article>`;
    }).join("");
  }

  function render() {
    if (!S) {
      $("#stSub").textContent = "스토리 데이터를 불러오지 못했습니다.";
      return;
    }
    const gen = S.generated_from || {};
    $("#stSub").textContent = `전체 검증 판정: ${S.verdict} · ${S.stories.length}건 · 백테스트 ${gen.backtest || "–"} / 모형 ${gen.model || "–"}${T ? " / 오늘 신호 " + T.as_of : ""}.`;
    const tags = [["all", `전체 (${S.stories.length})`]].concat(
      Array.from(new Set(S.stories.map((x) => x.tag))).map((t) => [t, t])
    );
    G.seg($("#stFilter"), tags, st.tag, (v) => { st.tag = v; draw(); });
    draw();
  }
  G.rerender = render;
  render();
  G.footer();
})();
