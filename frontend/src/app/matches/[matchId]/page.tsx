import { MatchDetailScreen } from "@/components/screens/match-detail-screen";

export default async function MatchPage({
  params,
}: PageProps<"/matches/[matchId]">) {
  const { matchId } = await params;
  return <MatchDetailScreen key={matchId} matchId={matchId} />;
}
