import { ModelSourceEditor } from "@/features/inspector/ModelSourceEditor"
import { ModelTransformationsEditor } from "@/features/inspector/ModelTransformationsEditor"
import { useCamStore } from "@/store/camStore"

export function ModelEditor({ name }: { name: string }) {
  const model = useCamStore((state) => state.doc.models[name])
  if (!model) return null
  return (
    <div className="flex flex-col gap-6">
      <ModelSourceEditor name={name} />
      <ModelTransformationsEditor name={name} />
    </div>
  )
}
