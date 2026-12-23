// 작업판: `task ls --json`(상태 파일 기준)과 terminals()(실시간 에이전트 상태)를 합쳐 보여 준다.
// 보기·이동·파일 열기만 한다. 병합·닫기·push는 하지 않는다(메인 세션이 task 명령으로).
import { View, div } from "gpui-kit";
import { v_flex, h_flex } from "gpui-base";
import { exec, terminals, theme, run, notify, setBadge, checking, watchFolder, home, openOverlay, closeOverlay, props } from "herdr";

const TASK = () => `${home()}/.local/bin/task`;
const STATE_DIR = () => `${home()}/.local/state/herdr-task`;
const WATCH_STAGES = ["검토 대기", "계획 승인 대기"];

export default class TaskBoard extends View {
  init(_props, cx) {
    this.views = [];
    this.loaded = false;
    this.error = null;
    this.busy = false;
    const p = props();
    this.overlay = p?.view === "text" ? p : null; // review 덮개 창으로 열린 복사본
    if (this.overlay || checking()) return;
    this.refresh(cx);
    cx.timer.every(30000, (cx) => this.refresh(cx)); // git 숫자·겹침은 30초마다
    cx.spawn(async (cx) => {
      for (;;) {
        try { await watchFolder(STATE_DIR()); } catch { return; }
        this.refresh(cx);
      }
    });
  }

  refresh(cx) {
    if (this.busy) return;
    this.busy = true;
    cx.spawn(async (cx) => {
      try {
        const r = await exec(TASK(), ["ls", "--json"], { timeout: 20000 });
        if (r.code !== 0) throw new Error((r.stderr || r.stdout || "task ls 실패").trim());
        const next = JSON.parse(r.stdout);
        this.announce(next);
        this.views = next;
        this.error = null;
        this.loaded = true;
        this.updateBadge();
      } catch (e) {
        this.error = String(e.message || e).slice(0, 200);
      } finally {
        this.busy = false;
        cx.notify();
      }
    });
  }

  // 단계가 바뀌면 알린다(처음 읽을 때는 알리지 않는다).
  announce(next) {
    if (!this.loaded) return;
    const old = new Map(this.views.map((v) => [v.id, v.stage]));
    for (const v of next) {
      const before = old.get(v.id);
      if (before !== undefined && before !== v.stage) {
        notify({ title: `작업 ${v.title}`, body: `${before} → ${v.stage}`, level: WATCH_STAGES.includes(v.stage) || v.stage === "중단됨" ? "warning" : "info" });
      }
    }
  }

  agentOf(v) {
    const t = terminals().find((x) => x.address === v.terminal);
    return t && t.state !== "finished" ? (t.status || "unknown") : "gone";
  }

  updateBadge() {
    const n = this.views.filter((v) => WATCH_STAGES.includes(v.stage) || this.agentOf(v) === "blocked").length;
    setBadge(n ? String(n) : null);
  }

  openText(title, text) {
    openOverlay({ mod: "task-board", props: { view: "text", title, text }, kind: "dialog", width: 720, height: 520 });
  }

  review(v) {
    exec(TASK(), ["review", v.id], { timeout: 30000 }).then((r) => {
      this.openText(`검토 ${v.title}`, (r.stdout || r.stderr || "(출력 없음)").trim());
    });
  }

  openFile(path, what) {
    if (!path) return notify({ title: what, body: "없습니다.", level: "warning" });
    exec("open", [path]).then((r) => { if (r.code !== 0) notify({ title: what, body: `열 수 없습니다: ${path}`, level: "warning" }); });
  }

  button(t, id, label, onClick) {
    return div().id(id).px(6).h(20).flex().items_center().rounded(4).text_size(11).text_color(t.foreground)
      .bg(t.raised).hover((s) => s.bg(t.hover)).on_click(onClick).child(label);
  }

  row(t, v) {
    const agent = this.agentOf(v);
    const color = { working: t.working, blocked: t.blocked, done: t.done, idle: t.idle, gone: t.dim }[agent] ?? t.unknown;
    const stopped = v.stage === "중단됨";
    const buttons = h_flex().gap(4).flex_wrap();
    if (agent !== "gone") buttons.child(this.button(t, `${v.id}-tab`, "탭으로", () => run("agent.focus", { terminal: v.terminal })));
    if (v.space) buttons.child(this.button(t, `${v.id}-space`, "스페이스", () => run("space.select", { id: v.space })));
    buttons.child(this.button(t, `${v.id}-report`, "보고서", () => this.openFile(v.report, "보고서")));
    if (v.plan) buttons.child(this.button(t, `${v.id}-plan`, "계획", () => this.openFile(v.plan, "계획")));
    buttons.child(this.button(t, `${v.id}-review`, "review", () => this.review(v)));
    if (stopped) buttons.child(this.button(t, `${v.id}-resume`, "다시 잇기", () =>
      notify({ title: "중단된 작업", body: `메인 세션에서 task resume ${v.id}`, level: "info" })));
    return v_flex().id(`row-${v.id}`).gap(3).p(8).rounded(6).bg(t.surface)
      .child(h_flex().gap(6).items_center()
        .child(div().size(8).flex_none().rounded(4).bg(color))
        .child(div().flex_1().truncate().text_size(13).font_semibold().text_color(t.foreground).child(v.title))
        .child(div().flex_none().text_size(11).text_color(color).child(agent)))
      .child(h_flex().gap(8).text_size(11).text_color(t.muted)
        .child(div().text_color(stopped ? t.blocked : t.foreground).child(v.stage))
        .child(div().child(`↑${v.ahead} ↓${v.behind}`))
        .child(div().child(`변경 ${v.dirty}`))
        .when(Boolean(v.item), (el) => el.child(div().child(v.item))))
      .when(v.overlap.length > 0, (el) => el.child(
        div().text_size(11).text_color(t.blocked).child(`⚠ 겹침: ${v.overlap.join(", ")}`)))
      .child(buttons);
  }

  renderText(t) {
    const o = this.overlay;
    return v_flex().size_full().bg(t.popover).p(12).gap(8)
      .child(h_flex().justify_between().items_center()
        .child(div().text_size(14).font_semibold().text_color(t.foreground).child(o.title))
        .child(this.button(t, "close", "닫기", () => closeOverlay(props().overlay))))
      .child(div().id("text").flex_1().overflow_y_scrollbar().text_size(12).text_color(t.foreground)
        .child(v_flex().children(String(o.text).split("\n").map((ln) => div().child(ln || " ")))));
  }

  render(cx) {
    const t = theme();
    if (this.overlay) return this.renderText(t);
    const groups = new Map();
    for (const v of this.views) {
      if (!groups.has(v.repo)) groups.set(v.repo, []);
      groups.get(v.repo).push(v);
    }
    const body = v_flex().gap(6);
    if (this.error) body.child(div().text_size(12).text_color(t.blocked).child(`작업 목록을 읽지 못했습니다: ${this.error}`));
    if (!this.views.length && !this.error) body.child(div().text_size(12).text_color(t.muted).child("진행 중인 작업이 없습니다."));
    for (const [repo, list] of groups) {
      body.child(div().pt(6).text_size(11).font_semibold().text_color(t.dim).child(repo.split("/").pop()));
      for (const v of list) body.child(this.row(t, v));
    }
    return v_flex().id("task-board").size_full().bg(t.background).p(10).gap(6)
      .child(div().text_size(13).font_semibold().text_color(t.foreground).child("작업판"))
      .child(div().id("task-scroll").flex_1().overflow_y_scrollbar().child(body));
  }
}
