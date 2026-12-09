import { TeamDetailScreen } from "@/components/screens/team-detail-screen";

export default async function TeamPage({
  params,
}: PageProps<"/teams/[teamId]">) {
  const { teamId } = await params;
  return <TeamDetailScreen teamId={teamId} />;
}
