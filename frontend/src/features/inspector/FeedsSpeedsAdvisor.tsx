import { useState } from "react"
import { Calculator, Loader2 } from "lucide-react"
import { toast } from "sonner"

import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { FormSection, SelectField } from "@/components/fields"
import { apiPost, errorMessage } from "@/api/client"
import type { AdvisorResult, OperationKind } from "@/api/types"
import { useCamStore } from "@/store/camStore"

const OPERATION_LABELS: Record<OperationKind, string> = {
  roughing: "Roughing",
  finishing: "Finishing",
  engraving: "Engraving",
}

export function FeedsSpeedsAdvisor({ name }: { name: string }) {
  const tool = useCamStore((state) => state.doc.tools[name])
  const materials = useCamStore((state) => state.doc.materials)
  const machines = useCamStore((state) => state.doc.machines)
  const projectId = useCamStore((state) => state.projectId)
  const library = useCamStore((state) => state.library)
  const dirty = useCamStore((state) => state.dirty)
  const saveProject = useCamStore((state) => state.saveProject)
  const updateItem = useCamStore((state) => state.updateItem)
  const [materialName, setMaterialName] = useState("")
  const [machineName, setMachineName] = useState("")
  const [operation, setOperation] = useState<OperationKind>("roughing")
  const [loading, setLoading] = useState(false)
  const [result, setResult] = useState<AdvisorResult | null>(null)

  if (!tool) return null

  const materialNames = Object.keys(materials)
  const machineNames = Object.keys(machines)
  const effectiveMaterial = materials[materialName] ? materialName : (materialNames[0] ?? "")
  const effectiveMachine = machines[machineName] ? machineName : (machineNames[0] ?? "")
  const operations: OperationKind[] =
    library?.operations ?? ["roughing", "finishing", "engraving"]

  const calculate = async () => {
    if (!projectId || !effectiveMaterial) return
    if (dirty) {
      const saved = await saveProject({ silent: true })
      if (!saved) return
    }
    setLoading(true)
    try {
      const advice = await apiPost<AdvisorResult>(`/projects/${projectId}/advisor`, {
        tool: name,
        material: effectiveMaterial,
        machine: effectiveMachine || null,
        operation,
      })
      setResult(advice)
    } catch (error) {
      toast.error(errorMessage(error))
    } finally {
      setLoading(false)
    }
  }

  const applyAdvice = () => {
    if (!result) return
    updateItem("tools", name, {
      ...tool,
      feed: result.recommended.feed,
      spindle: { ...tool.spindle, speed: result.recommended.spindle_speed },
    })
    toast.success("Applied feed rate and spindle speed to the tool")
  }

  return (
    <FormSection title="Feeds & speeds advisor">
      {materialNames.length === 0 ? (
        <p className="text-xs text-muted-foreground">
          Add a material in the Materials section to calculate feeds and speeds.
        </p>
      ) : (
        <>
          <SelectField
            label="Material"
            value={effectiveMaterial}
            options={materialNames.map((item) => ({ value: item, label: item }))}
            onChange={setMaterialName}
          />
          <SelectField
            label="Machine (optional)"
            value={effectiveMachine}
            options={[
              { value: "", label: "No machine limits" },
              ...machineNames.map((item) => ({ value: item, label: item })),
            ]}
            onChange={setMachineName}
          />
          <SelectField
            label="Operation"
            value={operation}
            options={operations.map((item) => ({
              value: item,
              label: OPERATION_LABELS[item] ?? item,
            }))}
            onChange={(value) => setOperation(value as OperationKind)}
          />
          <Button
            variant="outline"
            size="sm"
            onClick={() => void calculate()}
            disabled={loading || !projectId}
            title="Calculate recommended feeds and speeds"
          >
            {loading ? (
              <Loader2 className="animate-spin" data-icon="inline-start" />
            ) : (
              <Calculator data-icon="inline-start" />
            )}
            Calculate
          </Button>
          {result ? (
            <div className="flex flex-col gap-2 rounded-lg border p-3 text-xs">
              <div className="flex items-center justify-between gap-2">
                <span className="font-medium">Recommended</span>
                <div className="flex items-center gap-1">
                  {result.limits.spindle_clamped ? (
                    <Badge variant="secondary">rpm limited</Badge>
                  ) : null}
                  {result.limits.feed_clamped ? (
                    <Badge variant="secondary">feed limited</Badge>
                  ) : null}
                </div>
              </div>
              <dl className="grid grid-cols-[1fr_auto] gap-x-3 gap-y-1">
                <dt className="text-muted-foreground">Spindle speed</dt>
                <dd className="tabular-nums">
                  {Math.round(result.recommended.spindle_speed)} rpm
                </dd>
                <dt className="text-muted-foreground">Feed rate</dt>
                <dd className="tabular-nums">{result.recommended.feed.toFixed(0)} mm/min</dd>
                <dt className="text-muted-foreground">Plunge feed</dt>
                <dd className="tabular-nums">
                  {result.recommended.plunge_feedrate.toFixed(0)} mm/min
                </dd>
                <dt className="text-muted-foreground">Max step-down</dt>
                <dd className="tabular-nums">{result.recommended.step_down.toFixed(2)} mm</dd>
                <dt className="text-muted-foreground">Chip load</dt>
                <dd className="tabular-nums">{result.chip_load.toFixed(3)} mm/tooth</dd>
              </dl>
              {result.warnings.length > 0 ? (
                <ul className="list-disc pl-4 text-muted-foreground">
                  {result.warnings.map((warning) => (
                    <li key={warning}>{warning}</li>
                  ))}
                </ul>
              ) : null}
              <Button
                size="sm"
                onClick={applyAdvice}
                title="Apply recommended feed and spindle speed to this tool"
              >
                Apply to tool
              </Button>
            </div>
          ) : null}
        </>
      )}
    </FormSection>
  )
}
