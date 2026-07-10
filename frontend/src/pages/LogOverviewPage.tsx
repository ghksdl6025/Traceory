import AgentQuestionBox from "../components/AgentQuestionBox";
import LogProfileCard from "../components/LogProfileCard";
import type { LogProfileResponse } from "../types/api";

type Props = {
  profile: LogProfileResponse;
  onAsk: (question: string) => void;
  busy?: boolean;
};

export default function LogOverviewPage({ profile, onAsk, busy }: Props) {
  return (
    <>
      <LogProfileCard profile={profile} />
      <AgentQuestionBox onSubmit={onAsk} busy={busy} />
    </>
  );
}
