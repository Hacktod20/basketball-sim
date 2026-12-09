import Image from "next/image";

interface TeamMarkProps {
  teamId: string;
  size?: number;
}

export function TeamMark({ teamId, size = 30 }: TeamMarkProps) {
  return (
    <Image
      src={`/nba/teams/${teamId}/small.png`}
      alt=""
      aria-hidden="true"
      width={size}
      height={size}
      sizes={`${size}px`}
      unoptimized
    />
  );
}
