"use client";

import ChevronLeftRounded from "@mui/icons-material/ChevronLeftRounded";
import ChevronRightRounded from "@mui/icons-material/ChevronRightRounded";
import Image from "next/image";
import { useEffect, useId, useRef, useState } from "react";

import styles from "./date-selector.module.css";

function formatDate(date: Date) {
  const day = String(date.getDate()).padStart(2, "0");
  const month = String(date.getMonth() + 1).padStart(2, "0");
  const weekday = date
    .toLocaleDateString("en", { weekday: "short" })
    .slice(0, 2)
    .toUpperCase();

  return `${day}/${month} ${weekday}`;
}

function getMonthDates(date: Date) {
  const year = date.getFullYear();
  const month = date.getMonth();
  const numberOfDays = new Date(year, month + 1, 0).getDate();

  return Array.from({ length: numberOfDays }, (_, day) => new Date(year, month, day + 1));
}

export function DateSelector({
  selectedDate,
  onDateChange,
  variant = "default",
  className,
}: {
  selectedDate: Date;
  onDateChange: (date: Date) => void;
  variant?: "default" | "wide";
  className?: string;
}) {
  const [isDateListOpen, setIsDateListOpen] = useState(false);
  const dateSelectorRef = useRef<HTMLDivElement>(null);
  const selectedDateOptionRef = useRef<HTMLButtonElement>(null);
  const dateOptionsId = useId();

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
    const nextDate = new Date(selectedDate);
    nextDate.setDate(nextDate.getDate() + days);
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
        onClick={() => moveDate(-1)}
      >
        <ChevronLeftRounded aria-hidden="true" />
      </button>
      <button
        className={styles.dateButton}
        type="button"
        aria-label={`Choose date, ${selectedDate.toLocaleDateString("en", { dateStyle: "full" })}`}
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
        <span>{formatDate(selectedDate)}</span>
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
          {getMonthDates(selectedDate).map((date) => {
            const isSelected =
              date.getFullYear() === selectedDate.getFullYear() &&
              date.getMonth() === selectedDate.getMonth() &&
              date.getDate() === selectedDate.getDate();

            return (
              <button
                key={date.toISOString()}
                ref={isSelected ? selectedDateOptionRef : undefined}
                className={`${styles.dateOption} ${isSelected ? styles.dateOptionSelected : ""}`}
                type="button"
                aria-pressed={isSelected}
                onClick={() => {
                  onDateChange(date);
                  setIsDateListOpen(false);
                }}
              >
                {formatDate(date)}
              </button>
            );
          })}
        </div>
      )}
    </div>
  );
}
