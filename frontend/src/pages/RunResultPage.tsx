import AnswerCard from "../components/AnswerCard";
import ApprovalCard from "../components/ApprovalCard";
import ArtifactList from "../components/ArtifactList";
import ToolProposalCard from "../components/ToolProposalCard";
import type { RunArtifact, RunResultResponse } from "../types/api";

type Props = {
  run: RunResultResponse;
  artifacts: RunArtifact[];
};

export default function RunResultPage({ run, artifacts }: Props) {
  return (
    <>
      <AnswerCard run={run} />
      {(run.requires_approval || run.approval_id) && <ApprovalCard approvalId={run.approval_id} />}
      {(run.has_tool_proposal || run.tool_proposal_id) && <ToolProposalCard proposalId={run.tool_proposal_id} />}
      <ArtifactList runId={run.run_id} artifacts={artifacts} />
    </>
  );
}
