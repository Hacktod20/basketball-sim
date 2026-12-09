"use client";

import ArrowBackIosNewRounded from "@mui/icons-material/ArrowBackIosNewRounded";
import ArrowForwardIosRounded from "@mui/icons-material/ArrowForwardIosRounded";

import styles from "./round-selector.module.css";

export function RoundSelector({
  round,
  roundCount,
  onRoundChange,
}: {
  round: number;
  roundCount: number;
  onRoundChange: (round: number) => void;
}) {
  const firstRound = Math.max(1, Math.min(round - 2, roundCount - 4));
  const rounds = Array.from(
    { length: Math.min(5, roundCount) },
    (_, index) => firstRound + index,
  );

  return (
    <section className={styles.panel} aria-label="Choose virtual round">
      <div className={styles.heading}>
        <span>VIRTUAL ROUND</span>
        <strong>Round {round} of {roundCount}</strong>
      </div>
      <div className={styles.controls}>
        <button
          className={styles.arrow}
          type="button"
          aria-label="Previous round"
          disabled={round <= 1}
          onClick={() => onRoundChange(round - 1)}
        >
          <ArrowBackIosNewRounded aria-hidden="true" />
        </button>
        <div className={styles.rounds} role="group" aria-label="Select round">
          {rounds.map((option) => (
            <button
              className={`${styles.round} ${option === round ? styles.roundActive : ""}`}
              key={option}
              type="button"
              aria-label={`Round ${option}`}
              aria-pressed={option === round}
              onClick={() => onRoundChange(option)}
            >
              {option}
            </button>
          ))}
        </div>
        <button
          className={styles.arrow}
          type="button"
          aria-label="Next round"
          disabled={round >= roundCount}
          onClick={() => onRoundChange(round + 1)}
        >
          <ArrowForwardIosRounded aria-hidden="true" />
        </button>
      </div>
    </section>
  );
}
