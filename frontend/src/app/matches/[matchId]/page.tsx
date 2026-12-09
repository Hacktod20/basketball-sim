import { notFound } from "next/navigation";

import { MatchDetailScreen } from "@/components/screens/match-detail-screen";
import { getGame, matchDetails } from "@/lib/preview-data";

export default async function MatchPage({
  params,
}: PageProps<"/matches/[matchId]">) {
  const { matchId } = await params;
  const game = getGame(matchId);
  const details = matchDetails[matchId];

  if (!game || !details) {
    notFound();
  }

  return <MatchDetailScreen game={game} />;
}
