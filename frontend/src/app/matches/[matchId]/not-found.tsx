import Link from "next/link";

import styles from "./not-found.module.css";

export default function MatchNotFound() {
  return (
    <section className={styles.emptyState} aria-labelledby="match-not-found-title">
      <h1 id="match-not-found-title">Match details unavailable</h1>
      <p>Match information will appear here when it is available.</p>
      <Link href="/">Back to games</Link>
    </section>
  );
}
