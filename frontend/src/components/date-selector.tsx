"use client";

import ChevronLeftRounded from "@mui/icons-material/ChevronLeftRounded";
import ChevronRightRounded from "@mui/icons-material/ChevronRightRounded";
import Image from "next/image";
import { useEffect, useId, useRef, useState } from "react";

import {
  addCalendarDays,
  dateFromDateKey,
  dateKeyInTimeZone,
} from "@/lib/basketball-data";

import styles from "./date-selector.module.css";

function formatDate(date: Date, timeZone: string) {
  const [, month, day] = dateKeyInTimeZone(date, timeZone).split("-");
  const weekday = new Intl.DateTimeFormat("en", {
    weekday: "short",
    timeZone,
  }).format(date).slice(0, 2).toUpperCase();

  return `${day}/${month} ${weekday}`;
}

function getMonthDates(
  date: Date,
  timeZone: string,
  minimumDateKey?: string,
) {
  const [year, month] = dateKeyInTimeZone(date, timeZone).split("-").map(Number);
  const numberOfDays = new Date(Date.UTC(year!, month!, 0)).getUTCDate();

  return Array.from({ length: numberOfDays }, (_, index) =>
    dateFromDateKey(
      `${year}-${String(month).padStart(2, "0")}-${String(index + 1).padStart(2, "0")}`,
      timeZone,
    ),
  ).filter(
    (value) =>
      !minimumDateKey ||
      dateKeyInTimeZone(value, timeZone) >= minimumDateKey,
  );
}

export function DateSelector({
  selectedDate,
  timeZone,
  minimumDate,
  onDateChange,
  variant = "default",
  className,
}: {
  selectedDate: Date;
  timeZone: string;
  minimumDate?: Date;
  onDateChange: (date: Date) => void;
  variant?: "default" | "wide";
  className?: string;
}) {
  const [isDateListOpen, setIsDateListOpen] = useState(false);
  const dateSelectorRef = useRef<HTMLDivElement>(null);
  const selectedDateOptionRef = useRef<HTMLButtonElement>(null);
  const dateOptionsId = useId();
  const minimumDateKey = minimumDate
    ? dateKeyInTimeZone(minimumDate, timeZone)
    : undefined;
  const selectedDateKey = dateKeyInTimeZone(selectedDate, timeZone);

  useEffect(() => {
    if (!isDateListOpen) return;

    function handlePointerDown(event: PointerEvent) {
      if (
        event.target instanceof Node &&
        !dateSelectorRef.current?.contains(event.target)
      ) {
        setIsDateListOpen(false);
      }
    }

    function handleKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape") setIsDateListOpen(false);
    }

    document.addEventListener("pointerdown", handlePointerDown);
    document.addEventListener("keydown", handleKeyDown);

    return () => {
      document.removeEventListener("pointerdown", handlePointerDown);
      document.removeEventListener("keydown", handleKeyDown);
    };
  }, [isDateListOpen]);

  useEffect(() => {
    if (isDateListOpen) {
      selectedDateOptionRef.current?.scrollIntoView({ block: "nearest" });
    }
  }, [isDateListOpen, selectedDate]);

  function moveDate(days: number) {
    const nextDate = addCalendarDays(selectedDate, days, timeZone);
    if (
      minimumDateKey &&
      dateKeyInTimeZone(nextDate, timeZone) < minimumDateKey
    ) return;
    onDateChange(nextDate);
    setIsDateListOpen(false);
  }

  return (
    <div
      className={`${styles.dateSelector} ${variant === "wide" ? styles.dateSelectorWide : ""} ${className ?? ""}`}
      ref={dateSelectorRef}
    >
      <button
        className={styles.dateStep}
        type="button"
        aria-label="Previous day"
        disabled={minimumDateKey !== undefined && selectedDateKey <= minimumDateKey}
        onClick={() => moveDate(-1)}
      >
        <ChevronLeftRounded aria-hidden="true" />
      </button>
      <button
        className={styles.dateButton}
        type="button"
        aria-label={`Choose date, ${selectedDate.toLocaleDateString("en", { dateStyle: "full", timeZone })}`}
        aria-expanded={isDateListOpen}
        aria-controls={dateOptionsId}
        onClick={() => setIsDateListOpen((open) => !open)}
      >
        <Image
          className={styles.calendarIcon}
          src="/icon/calender.png"
          alt=""
          width={16}
          height={16}
        />
        <span>{formatDate(selectedDate, timeZone)}</span>
      </button>
      <button
        className={styles.dateStep}
        type="button"
        aria-label="Next day"
        onClick={() => moveDate(1)}
      >
        <ChevronRightRounded aria-hidden="true" />
      </button>

      {isDateListOpen && (
        <div
          className={styles.dateOptions}
          id={dateOptionsId}
          role="group"
          aria-label="Choose a date"
        >
          {getMonthDates(selectedDate, timeZone, minimumDateKey).map((date) => {
            const dateKey = dateKeyInTimeZone(date, timeZone);
            const isSelected = dateKey === selectedDateKey;

            return (
              <button
                key={dateKey}
                ref={isSelected ? selectedDateOptionRef : undefined}
                className={`${styles.dateOption} ${isSelected ? styles.dateOptionSelected : ""}`}
                type="button"
                aria-pressed={isSelected}
                onClick={() => {
                  onDateChange(date);
                  setIsDateListOpen(false);
                }}
              >
                {formatDate(date, timeZone)}
              </button>
            );
          })}
        </div>
      )}
    </div>
  );
}
