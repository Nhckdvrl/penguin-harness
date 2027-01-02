/**
 * `GoalStatusBanner`: the live goal line above the composer, a harness note (TranscriptNote)
 * across the column — objective excerpt, round count, token usage against the budget, and the
 * terminal state once the run ends. For a goal that is not persistent the stop control is the
 * regular abort (one signal spans the whole goal loop server-side). A persistent goal
 * (PRFC-0032) also lives between runs, so its line adds what a rest waits for and the time the
 * goal has run against its limit, the total once it has ended, and carries a stop of its own,
 * which also ends a goal at rest: there is no run then for the composer's stop to interrupt. It
 * goes by the width of its own column, which a panel beside the chat can make narrow on a wide
 * screen: what the rest waits for outlasts the figures there, and a button opens them all in
 * full. (Round inputs themselves render as regular user messages with a harness-origin caption —
 * see message-item.tsx; no goal-specific message rendering remains.)
 */
import { useEffect, useId, useState, type ReactNode } from "react";
import { createPortal } from "react-dom";
import {
  GlyphIcon,
  ICONS,
  InlineIconButton,
  KeyValue,
  KeyValueRow,
  Pill,
  Spinner,
  TranscriptNote,
  usePortalPanel,
  type ToneName,
} from "@prismshadow/penguin-ui";
import { S, humanizeTokens, stopGoal, toastApiError } from "@prismshadow/penguin-web/internal";

import { GOAL_ICON, formatGoalDuration, isGoalLive, type GoalBannerState } from "./goal-use";

/** A run still going is neutral; one that ended reached its goal or stopped short of it. */
const STATUS_TONE: Record<GoalBannerState["status"], ToneName> = {
  active: "neutral",
  resting: "neutral",
  complete: "success",
  blocked: "attention",
  budget_limited: "attention",
  time_limited: "attention",
  cancelled: "neutral",
  aborted: "attention",
};

/** The wall clock, re-read every `everyMs` while `on`: a resting goal's elapsed time moves with nothing on the stream. */
function useNow(on: boolean, everyMs = 15_000): number {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    if (!on) return;
    setNow(Date.now());
    const timer = setInterval(() => setNow(Date.now()), everyMs);
    return () => clearInterval(timer);
  }, [on, everyMs]);
  return now;
}

/** Panel geometry in real pixels: usePortalPanel clamps the left edge with this width. */
const DETAILS_WIDTH = 264;
/** Only decides whether the panel opens up or down: over the conversation, not over the composer. */
const DETAILS_HEIGHT = 360;

/**
 * A persistent goal's facts in full, behind a button on its line. The line leaves some out in a
 * narrow column and shortens what it waits for in any; the hints that say it whole need a pointer
 * that hovers, which a finger does not.
 */
function GoalDetails({ children }: { children: ReactNode }) {
  const [open, setOpen] = useState(false);
  const panelId = useId();
  const { triggerRef, panelRef, position } = usePortalPanel({
    open,
    onClose: () => setOpen(false),
    estimatedHeight: DETAILS_HEIGHT,
    panelWidth: DETAILS_WIDTH,
  });
  return (
    <>
      <InlineIconButton
        ref={triggerRef}
        label={S.chat.goalDetails}
        aria-expanded={open}
        aria-controls={open ? panelId : undefined}
        onClick={() => setOpen(!open)}
        className="shrink-0"
      >
        <GlyphIcon d={ICONS.info} />
      </InlineIconButton>
      {open &&
        position &&
        createPortal(
          <div
            ref={panelRef}
            id={panelId}
            role="group"
            aria-label={S.chat.goalDetails}
            style={{
              position: "fixed",
              top: position.topPx,
              bottom: position.bottomPx,
              left: position.left,
              width: DETAILS_WIDTH,
              maxWidth: "calc(100vw - 32px)",
            }}
            className="anim-pop z-popover max-h-[70vh] overflow-y-auto rounded-md border border-line bg-overlay p-3 text-xs shadow-lg"
          >
            <KeyValue>{children}</KeyValue>
          </div>,
          document.body,
        )}
    </>
  );
}

export function GoalStatusBanner({
  goal,
  sessionId = null,
}: {
  goal: GoalBannerState;
  /** The Session whose goal this is: what a persistent goal's stop addresses. */
  sessionId?: string | null;
}) {
  const persistent = goal.persistent;
  const live = isGoalLive(goal);
  const now = useNow(persistent !== undefined && live);
  const [stopping, setStopping] = useState(false);
  const used = humanizeTokens(goal.used);
  const budget = goal.budget > 0 ? humanizeTokens(goal.budget) : null;
  const progress = S.chat.goalProgress(goal.rounds, budget === null ? used : `${used}/${budget}`);
  const started = Date.parse(persistent?.startedAt ?? "");
  const deadline = Date.parse(persistent?.deadline ?? "");
  const until = live ? now : Date.parse(persistent?.endedAt ?? "");
  const ran = Number.isFinite(until - started) ? formatGoalDuration(until - started) : null;
  const limit = Number.isFinite(deadline - started) ? formatGoalDuration(deadline - started) : null;
  const status =
    goal.status === "active" && persistent?.wrapUp
      ? S.chat.goalWrappingUp
      : S.chat.goalStatus[goal.status];
  // The work started last comes first: a server that runs all along was there before it.
  const awaited = goal.status === "resting" ? [...(persistent?.awaiting ?? [])].reverse() : [];
  const waiting = awaited.length > 0 ? S.chat.goalWaitingFor(awaited.join(" · ")) : null;
  const stop = async (id: string) => {
    setStopping(true);
    try {
      await stopGoal(id);
    } catch (e) {
      toastApiError(e);
    } finally {
      setStopping(false);
    }
  };
  return (
    <div className="@container anim-fade mb-2">
      <TranscriptNote
        width="fill"
        mark={GOAL_ICON}
        label={S.chat.goalLabel}
        subject={goal.objective}
        truncate
        meta={persistent ? [] : [progress]}
        end={
          <>
            {/* A persistent goal's own facts, in the note's detail ink. In a narrow column the
                figures give way first, then what the rest waits for: the objective, the state
                and the buttons are always in view, and the details have the facts in full. */}
            {persistent && (
              <span
                data-slot="detail"
                className={`hidden shrink-0 text-fg-subtle ${waiting !== null ? "@2xl:block" : "@md:block"}`}
              >
                {progress}
              </span>
            )}
            {waiting !== null && (
              // Shares the room with the objective: both truncate. The tooltip has the whole list.
              <span
                data-slot="detail"
                data-tooltip={waiting}
                data-tooltip-content="text"
                data-tooltip-extra={awaited.length > 1}
                className="hidden min-w-0 max-w-max flex-1 text-fg-subtle @md:flex"
              >
                <span className="truncate">{S.chat.goalWaitingFor(awaited[0]!)}</span>
                {awaited.length > 1 && (
                  <span className="shrink-0 pl-1">{`+${awaited.length - 1}`}</span>
                )}
              </span>
            )}
            {ran !== null && (
              <span data-slot="detail" className="hidden shrink-0 text-fg-subtle @2xl:block">
                {S.chat.goalElapsed(ran, limit)}
              </span>
            )}
            {persistent && (
              <GoalDetails>
                <KeyValueRow label={S.chat.goalRounds}>{goal.rounds}</KeyValueRow>
                <KeyValueRow label={S.usage.tokens}>
                  {budget === null ? used : `${used} / ${budget}`}
                </KeyValueRow>
                {ran !== null && (
                  <KeyValueRow label={S.chat.statElapsed}>
                    {limit === null ? ran : `${ran} / ${limit}`}
                  </KeyValueRow>
                )}
                {awaited.length > 0 && (
                  <KeyValueRow label={S.chat.goalWaiting}>
                    <ul className="space-y-1">
                      {awaited.map((what, i) => (
                        <li key={i}>{what}</li>
                      ))}
                    </ul>
                  </KeyValueRow>
                )}
              </GoalDetails>
            )}
            <Pill
              tone={STATUS_TONE[goal.status]}
              {...(waiting !== null ? { tooltip: waiting } : {})}
            >
              {status}
            </Pill>
            {persistent && live && sessionId !== null && (
              <InlineIconButton
                label={S.chat.goalStop}
                disabled={stopping}
                onClick={() => void stop(sessionId)}
                className="shrink-0"
              >
                {stopping ? (
                  <Spinner size="sm" label={S.chat.goalStop} />
                ) : (
                  // The composer's stop, at the line's size: a filled rounded square.
                  <svg width="10" height="10" viewBox="0 0 10 10" aria-hidden className="block">
                    <rect x="1" y="1" width="8" height="8" rx="1.5" fill="currentColor" />
                  </svg>
                )}
              </InlineIconButton>
            )}
          </>
        }
      />
    </div>
  );
}
