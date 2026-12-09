import { PlayerDetailScreen } from "@/components/screens/player-detail-screen";

export default async function PlayerPage({
  params,
}: PageProps<"/players/[playerId]">) {
  const { playerId } = await params;
  return <PlayerDetailScreen playerId={playerId} />;
}
