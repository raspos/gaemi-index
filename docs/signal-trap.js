(function () {
  const G = GS, $ = G.$, R = window.SIGNAL_RESEARCH, T = window.SIGNAL_TODAY;
  G.nav("trap");
  const st = { filter: "all", h: "20", strH: "20" };
  const TRAP_KEYS = ["chase", "dip", "profit", "stoploss"];
  const STREAK_META = [["buy10", "10일+ 매수"], ["buy5", "5일+ 매수"], ["buy3", "3일+ 매수"], ["sell3", "3일+ 매도"], ["sell5", "5일+ 매도"], ["sell10", "10일+ 매도"]];
  const trapCol = () => ({ chase: G.css("--down"), dip: G.css("--ind"), profit: G.css("--frg"), stoploss: G.css("--up") });
  const trapName = { chase: "추격매수형", dip: "저가매수형", profit: "차익실현형", stoploss: "손절매형" };

  function drawBubbles() {
    const tc = trapCol();
    $("#trapLegend").innerHTML = TRAP_KEYS.map((k) => `<span><i style="background:${tc[k]}"></i>${trapName[k]}</span>`).join("") +
      `<span class="mut">원 크기 = 5거래일 누적 거래대금</span>`;
    if (!T || !T.bubbles) {
      $("#bubbleLead").textContent = "오늘 버블 데이터를 불러오지 못했습니다.";
      $("#bubbleChart").innerHTML = `<div class="note">데이터가 없습니다.</div>`;
      $("#bubbleTbl").innerHTML = "";
      return;
    }
    const mLabel = (T.measure && R.measures && R.measures[T.measure]) ? R.measures[T.measure].label : "개인 순매수 강도";
    $("#bubbleLead").textContent = `${T.as_of} 기준 직전 5일 등락 ±5% 이상이면서 개인 강도 상위·하위 20%에 속한 종목(최대 160개). 세로축: ${mLabel}.`;
    const list = st.filter === "all" ? T.bubbles : T.bubbles.filter((x) => x.trap === st.filter);
    const nonRatio = T.measure && (T.measure.startsWith("m_abs") || T.measure === "m_z60" || T.measure === "m_streak");
    if (!list.length) {
      $("#bubbleChart").innerHTML = `<div class="note" style="padding:18px 0">선택한 유형에 해당하는 오늘 종목이 없습니다.</div>`;
    } else if (nonRatio) {
      $("#bubbleChart").innerHTML = `<div class="note" style="padding:18px 0">현재 선택된 모형 강도(${G.esc(mLabel)})가 비율 단위가 아니라 비율 버블 차트를 생략합니다. 아래 표에서 종목별 수치를 확인할 수 있습니다.</div>`;
    } else {
      const pts = list.filter((x) => x.ret5 != null && x.intensity != null).map((x) => ({
        x: x.ret5, y: x.intensity, r: x.amount5 || Math.abs(x.ind5_won || 1),
        color: tc[x.trap] || G.css("--neutral"),
        tip: `<b>${G.esc(x.name)}</b> (${G.esc(x.market)})<br>${trapName[x.trap] || ""}<br>5일 등락 ${G.pct(x.ret5, 1)} · 강도 ${G.pct(x.intensity, 1)}<br>5일 개인 순매수(추정) ${G.won(x.ind5_won)}`,
      }));
      if (!pts.length) {
        $("#bubbleChart").innerHTML = `<div class="note" style="padding:18px 0">표시할 좌표가 없습니다.</div>`;
      } else {
        G.bubble($("#bubbleChart"), pts, {
          yLabel: mLabel,
          quad: [[1, 1, "추격매수형", tc.chase], [-1, 1, "저가매수형", tc.dip], [1, -1, "차익실현형", tc.profit], [-1, -1, "손절매형", tc.stoploss]],
        });
      }
    }
    $("#bubbleNote").textContent = `표시 종목 ${G.num(list.length)}개 (전체 버블 ${G.num(T.bubbles.length)}개). 버블 위치는 최근 5일 주가 등락과 추정 순매수 강도 조합이며 실제 계좌 매입단가를 의미하지 않습니다.`;
    $("#bubbleTbl").innerHTML = `<thead><tr><th class="l">종목</th><th class="l">유형</th><th>개인 강도</th><th>5일 등락</th><th>5일 순매수(추정)</th><th>20일 부진확률</th><th>평균 초과수익</th><th>판정</th></tr></thead><tbody>` +
      list.slice(0, 30).map((x) => {
        const s = (x.signal && x.signal["20"]) || {};
        return `<tr><td class="nm">${G.esc(x.name)}<small>${G.esc(x.market)} · ${x.code}</small></td>
          <td class="l"><span style="color:${tc[x.trap] || "inherit"};font-weight:700">${trapName[x.trap] || x.trap}</span></td>
          <td>${nonRatio ? G.num(x.intensity, 2) : G.pct(x.intensity, 1)}</td>
          <td class="${G.cls(x.ret5)}">${G.pct(x.ret5, 1)}</td>
          <td class="${G.cls(x.ind5_won)}">${G.won(x.ind5_won)}</td>
          <td>${G.pct(s.p_under, 0, false)} <span class="mut">(비교 ${G.pct(s.p_under_ctrl, 0, false)})</span></td>
          <td class="${G.cls(s.mean_exc)}">${G.pct(s.mean_exc, 1)}</td><td>${G.pill(s.verdict)}</td></tr>`;
      }).join("") + `</tbody>`;
  }

  function drawTrap() {
    const tc = trapCol(), TR = R.trap;
    $("#trapCards").innerHTML = TRAP_KEYS.map((k) => {
      const o = TR[k], s = o[st.h] || {};
      return `<div class="card stat"><div class="lab" style="color:${tc[k]}">${o.label} · ${o.desc}</div>
        <div class="val ${G.sig(s.t) ? G.cls(s.mean_exc) : "mut"}">${G.pct(s.mean_exc)}</div>
        <div class="sub">${st.h}거래일 초과수익 · t=${s.t ?? "–"} · 하락확률 ${G.pct(s.p_down, 1, false)}</div>
        <div class="sub mut">표본 ${G.num(s.n)}건 (${G.num(s.days)}일)</div></div>`;
    }).join("");
    G.bars($("#trapChart"), TRAP_KEYS.map((k) => {
      const o = TR[k], s = o[st.h] || {};
      return { label: o.label, value: s.mean_exc, lo: s.ci && s.ci[0], hi: s.ci && s.ci[1], color: tc[k],
               tip: `${o.label} (${st.h}일)<br>평균 초과수익 ${G.pct(s.mean_exc)} (t=${s.t})<br>하락 확률 ${G.pct(s.p_down, 1, false)}` };
    }), { h: 250 });
    $("#trapTbl").innerHTML = `<thead><tr><th class="l">매매 패턴</th><th class="l">기준</th><th>1일</th><th>5일</th><th>20일</th><th>60일</th><th>20일 하락확률</th><th>20일 표본</th></tr></thead><tbody>` +
      TRAP_KEYS.map((k) => {
        const o = TR[k], s20 = o["20"] || {};
        return `<tr><td class="l"><b style="color:${tc[k]}">${o.label}</b></td><td class="l">${G.esc(o.desc)}</td>` +
          ["1", "5", "20", "60"].map((h) => { const s = o[h] || {}; return `<td class="${G.sig(s.t) ? G.cls(s.mean_exc) : "mut"}">${G.pct(s.mean_exc)}<br><span class="mut">t=${s.t ?? "–"}</span></td>`; }).join("") +
          `<td>${G.pct(s20.p_down, 1, false)}</td><td>${G.num(s20.n)}건</td></tr>`;
      }).join("") + `</tbody>`;
  }

  function drawStreak() {
    const SR = R.streak, h = st.strH;
    G.bars($("#strChart"), STREAK_META.map(([k, lab]) => {
      const s = (SR[k] && SR[k][h]) || {};
      return { label: lab, value: s.mean_exc, lo: s.ci && s.ci[0], hi: s.ci && s.ci[1],
               color: k.startsWith("buy") ? G.css("--ind") : G.css("--ink-3"),
               tip: `${lab} (${h}일)<br>평균 초과수익 ${G.pct(s.mean_exc)} (t=${s.t})<br>표본 ${G.num(s.n)}건` };
    }), { h: 250 });
    $("#strTbl").innerHTML = `<thead><tr><th class="l">연속 순매수·매도</th><th>5일</th><th>20일</th><th>60일</th><th>20일 하락확률</th><th>20일 표본</th></tr></thead><tbody>` +
      STREAK_META.map(([k, lab]) => {
        const o = SR[k] || {}, s20 = o["20"] || {};
        return `<tr><td class="l"><b>${lab}</b></td>` +
          ["5", "20", "60"].map((hh) => { const s = o[hh] || {}; return `<td class="${G.sig(s.t) ? G.cls(s.mean_exc) : "mut"}">${G.pct(s.mean_exc)}<br><span class="mut">t=${s.t ?? "–"}</span></td>`; }).join("") +
          `<td>${G.pct(s20.p_down, 1, false)}</td><td>${G.num(s20.n)}건</td></tr>`;
      }).join("") + `</tbody>`;
  }

  function render() {
    $("#trapSub").textContent = `분석 ${R.sample.start} ~ ${R.sample.end_signal} · 실제 계좌의 매입단가와 보유 기간은 알 수 없으므로 수급과 직전 5일 주가 등락 조합으로 추정 분류했습니다.`;
    $("#trapDef").textContent = (R.trap && R.trap.definition) || "";

    G.seg($("#trapFilter"), [["all", "전체"], ["chase", "추격매수"], ["dip", "저가매수"], ["profit", "차익실현"], ["stoploss", "손절매"]], st.filter, (v) => { st.filter = v; drawBubbles(); });
    drawBubbles();

    G.seg($("#trapH"), [["1", "1일"], ["5", "5일"], ["20", "20일"], ["60", "60일"]], st.h, (v) => { st.h = v; drawTrap(); });
    drawTrap();

    // 급락·급등
    const dc = R.dip_chase, cAll = G.css("--ink-3"), cBuy = G.css("--ind"), cSell = G.css("--up");
    $("#dcLegend").innerHTML = `<span><i style="background:${cAll}"></i>해당 급락·급등 전체</span><span><i style="background:${cBuy}"></i>개미 집중 매수(상위 10%)</span><span><i style="background:${cSell}"></i>개미 집중 매도(하위 10%)</span>`;
    const dcGroups = [];
    for (const nm of ["crash", "surge"]) {
      const o = dc[nm], tag = nm === "crash" ? "급락" : "급등";
      for (const hh of ["5", "20", "60"]) {
        dcGroups.push({
          label: `${tag} ${hh}일`,
          values: [["all", "전체", cAll], ["ind_buy_top10", "개미 매수", cBuy], ["ind_sell_bot10", "개미 매도", cSell]].map(([sk, sl, sc]) => {
            const v = o[sk][hh] || {};
            return { name: sl, value: v.mean_exc, lo: v.ci && v.ci[0], hi: v.ci && v.ci[1], t: v.t, color: sc };
          }),
        });
      }
    }
    G.groupBars($("#dcChart"), dcGroups, { h: 260 });
    $("#dcTbl").innerHTML = `<thead><tr><th class="l">구분</th><th>보유</th><th>전체 평균</th><th>개미 집중 매수</th><th>개미 집중 매도</th><th>개미 매수 − 전체 차이</th><th>매수 표본</th></tr></thead><tbody>` +
      ["crash", "surge"].flatMap((nm) => ["5", "20", "60"].map((hh) => {
        const o = dc[nm], a = o.all[hh] || {}, b = o.ind_buy_top10[hh] || {}, s = o.ind_sell_bot10[hh] || {}, sp = o[`buy_vs_all_${hh}`] || {};
        return `<tr><td class="l"><b>${G.esc(o.label)}</b></td><td>${hh}일</td>
          <td class="${G.cls(a.mean_exc)}">${G.pct(a.mean_exc)}</td>
          <td class="${G.sig(b.t) ? G.cls(b.mean_exc) : "mut"}">${G.pct(b.mean_exc)} <span class="mut">(t=${b.t ?? "–"})</span></td>
          <td class="${G.sig(s.t) ? G.cls(s.mean_exc) : "mut"}">${G.pct(s.mean_exc)} <span class="mut">(t=${s.t ?? "–"})</span></td>
          <td class="${G.sig(sp.t) ? G.cls(sp.spread) : "mut"}">${G.pp(sp.spread)} <span class="mut">(t=${sp.t ?? "–"})</span></td>
          <td>${G.num(b.n)}건</td></tr>`;
      })).join("") + `</tbody>`;

    G.seg($("#strH"), [["5", "5일"], ["20", "20일"], ["60", "60일"]], st.strH, (v) => { st.strH = v; drawStreak(); });
    drawStreak();
  }
  G.rerender = render;
  render();
  G.footer();
})();
