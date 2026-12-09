import styles from "./page-heading.module.css";

interface PageHeadingProps {
  title: string;
}

export function PageHeading({ title }: PageHeadingProps) {
  return <h1 className={styles.visuallyHidden}>{title}</h1>;
}
