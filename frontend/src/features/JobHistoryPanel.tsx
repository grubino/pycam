import { useEffect } from "react"
import { Download, History, Loader2, RotateCcw, Trash2 } from "lucide-react"

import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog"
import { Progress } from "@/components/ui/progress"
import type { Job, JobStatus } from "@/api/types"
import { jobKindLabel, useCamStore } from "@/store/camStore"

const ACTIVE: JobStatus[] = ["queued", "running"]

function jobTime(job: Job): string {
  const date = new Date(job.created_at)
  const created = Number.isNaN(date.getTime()) ? job.created_at : date.toLocaleString()
  if (ACTIVE.includes(job.status)) return created
  const seconds = (new Date(job.updated_at).getTime() - date.getTime()) / 1000
  return Number.isFinite(seconds) && seconds >= 0
    ? `${created} · ${seconds < 60 ? `${seconds.toFixed(1)} s` : `${Math.round(seconds / 60)} min`}`
    : created
}

export function JobHistoryPanel({
  open,
  onOpenChange,
}: {
  open: boolean
  onOpenChange: (open: boolean) => void
}) {
  const projectId = useCamStore((state) => state.projectId)
  const jobs = useCamStore((state) => state.jobsHistory)
  const loading = useCamStore((state) => state.jobsHistoryLoading)
  const loadJobHistory = useCamStore((state) => state.loadJobHistory)
  const clearJobHistory = useCamStore((state) => state.clearJobHistory)
  const cancelJobById = useCamStore((state) => state.cancelJobById)
  const downloadJobReport = useCamStore((state) => state.downloadJobReport)
  const downloadJobExport = useCamStore((state) => state.downloadJobExport)

  useEffect(() => {
    if (!open || !projectId) return
    void loadJobHistory(projectId)
    const timer = window.setInterval(() => void loadJobHistory(projectId), 2000)
    return () => window.clearInterval(timer)
  }, [open, projectId, loadJobHistory])

  const hasTerminal = jobs.some((job) => !ACTIVE.includes(job.status))

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-2xl">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2">
            <History className="size-4" />
            Job history
          </DialogTitle>
          <DialogDescription>
            Recent generation, export, simulation and report jobs for this project.
          </DialogDescription>
        </DialogHeader>
        <div className="flex items-center justify-between gap-2">
          <Button
            variant="outline"
            size="sm"
            onClick={() => void loadJobHistory()}
            disabled={loading || !projectId}
          >
            {loading ? (
              <Loader2 className="animate-spin" data-icon="inline-start" />
            ) : (
              <RotateCcw data-icon="inline-start" />
            )}
            Refresh
          </Button>
          <Button
            variant="ghost"
            size="sm"
            onClick={() => void clearJobHistory()}
            disabled={!hasTerminal || loading}
          >
            <Trash2 data-icon="inline-start" />
            Clear completed
          </Button>
        </div>
        <div className="flex max-h-[60vh] flex-col gap-2 overflow-y-auto pr-1">
          {jobs.length === 0 ? (
            <p className="py-6 text-center text-sm text-muted-foreground">
              {loading ? "Loading job history..." : "No jobs yet for this project."}
            </p>
          ) : (
            jobs.map((job) => {
              const active = ACTIVE.includes(job.status)
              const result = job.result
              return (
                <div key={job.id} className="flex flex-col gap-2 rounded-lg border p-3 text-xs">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="font-medium">{jobKindLabel(job.kind)}</span>
                    <Badge
                      variant={
                        job.status === "completed"
                          ? "secondary"
                          : job.status === "failed"
                            ? "destructive"
                            : "outline"
                      }
                    >
                      {job.status}
                    </Badge>
                  </div>
                  {active ? (
                    <div className="flex items-center gap-2">
                      <Progress value={job.progress ?? 0} className="h-1.5 flex-1" />
                      <span className="w-10 text-right tabular-nums text-muted-foreground">
                        {Math.round(job.progress ?? 0)}%
                      </span>
                    </div>
                  ) : null}
                  {job.message ? <p className="text-muted-foreground">{job.message}</p> : null}
                  {job.error ? <p className="text-destructive">{job.error}</p> : null}
                  <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-muted-foreground">
                    <span>{jobTime(job)}</span>
                    <div className="flex flex-wrap items-center gap-1">
                      {job.kind === "verification_report" &&
                      job.status === "completed" &&
                      result?.report_id ? (
                        <Button variant="outline" size="xs" onClick={() => void downloadJobReport(job)}>
                          <Download data-icon="inline-start" />
                          Report
                        </Button>
                      ) : null}
                      {job.kind === "run_export" && job.status === "completed" && result?.export ? (
                        <Button variant="outline" size="xs" onClick={() => void downloadJobExport(job)}>
                          <Download data-icon="inline-start" />
                          {result.filename ?? "Export"}
                        </Button>
                      ) : null}
                      {active ? (
                        <Button variant="destructive" size="xs" onClick={() => void cancelJobById(job.id)}>
                          Cancel
                        </Button>
                      ) : null}
                    </div>
                  </div>
                </div>
              )
            })
          )}
        </div>
      </DialogContent>
    </Dialog>
  )
}
