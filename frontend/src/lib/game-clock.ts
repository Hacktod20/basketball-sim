import type { PreviewGame } from "./preview-data";

export function getLivePeriodLabel(period: number | undefined) {
  const currentPeriod = Math.max(1, period ?? 1);
  return currentPeriod <= 4 ? `Q${currentPeriod}` : currentPeriod === 5 ? "OT" : `OT${currentPeriod - 4}`;
}

export function getLivePeriodName(period: number | undefined) {
  const currentPeriod = Math.max(1, period ?? 1);
  const ordinalNumber = currentPeriod <= 4 ? currentPeriod : currentPeriod - 4;
  const lastTwoDigits = ordinalNumber % 100;
  const suffix =
    lastTwoDigits >= 11 && lastTwoDigits <= 13
      ? "th"
      : ordinalNumber % 10 === 1
        ? "st"
        : ordinalNumber % 10 === 2
          ? "nd"
          : ordinalNumber % 10 === 3
            ? "rd"
            : "th";
  const ordinal = `${ordinalNumber}${suffix}`;

  return currentPeriod <= 4 ? `${ordinal} QUARTER` : `${ordinal} OVERTIME`;
}

export function getLiveMinute(game: Pick<PreviewGame, "clock" | "period">) {
  const clock = /^(\d{1,2}):(\d{2})$/.exec(game.clock ?? "");
  if (!clock || Number(clock[2]) > 59) return undefined;

  const period = Math.max(1, game.period ?? 1);
  const periodMinutes = period > 4 ? 5 : 12;
  const periodSeconds = periodMinutes * 60;
  const remainingSeconds = Math.min(
    periodSeconds,
    Number(clock[1]) * 60 + Number(clock[2]),
  );
  const elapsedSeconds = Math.max(0, periodSeconds - remainingSeconds);

  return Math.min(periodMinutes, Math.max(1, Math.ceil(elapsedSeconds / 60)));
}
