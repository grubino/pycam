import { useId, useState } from "react"
import type { ReactNode } from "react"

import { Checkbox } from "@/components/ui/checkbox"
import {
  Field,
  FieldDescription,
  FieldGroup,
  FieldLabel,
} from "@/components/ui/field"
import { Input } from "@/components/ui/input"
import {
  Select,
  SelectContent,
  SelectGroup,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select"
import { Switch } from "@/components/ui/switch"
import type { AxesValues, Limit3D, PercentAxes } from "@/api/types"

const AXES = ["x", "y", "z"] as const

export interface SelectOption {
  value: string
  label: string
}

export function FormSection({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="flex flex-col gap-2">
      <h3 className="text-xs font-semibold tracking-wide text-muted-foreground uppercase">
        {title}
      </h3>
      <FieldGroup className="gap-3">{children}</FieldGroup>
    </section>
  )
}

export function NumberField({
  label,
  value,
  onChange,
  step = 0.1,
  nullable = false,
  placeholder,
}: {
  label?: string
  value: number | null
  onChange: (value: number | null) => void
  step?: number
  nullable?: boolean
  placeholder?: string
}) {
  const id = useId()
  const [text, setText] = useState(value === null ? "" : String(value))
  const [lastValue, setLastValue] = useState(value)
  if (value !== lastValue) {
    setLastValue(value)
    setText(value === null ? "" : String(value))
  }
  const commit = (next: string) => {
    setText(next)
    if (next.trim() === "") {
      if (nullable) onChange(null)
      return
    }
    const parsed = Number(next)
    if (Number.isFinite(parsed)) onChange(parsed)
  }
  return (
    <Field>
      {label ? <FieldLabel htmlFor={id}>{label}</FieldLabel> : null}
      <Input
        id={id}
        type="number"
        step={step}
        value={text}
        placeholder={placeholder}
        onChange={(event) => commit(event.target.value)}
        onBlur={() => setText(lastValue === null ? "" : String(lastValue))}
      />
    </Field>
  )
}

export function LimitField({
  label,
  value,
  onChange,
}: {
  label?: string
  value: number | string
  onChange: (value: number | string) => void
}) {
  const id = useId()
  const valueString = String(value)
  const [text, setText] = useState(valueString)
  const [lastValue, setLastValue] = useState(valueString)
  if (valueString !== lastValue) {
    setLastValue(valueString)
    setText(valueString)
  }
  const commit = (next: string) => {
    setText(next)
    const trimmed = next.trim()
    if (trimmed === "") return
    if (trimmed.endsWith("%")) {
      const parsed = Number(trimmed.slice(0, -1))
      if (Number.isFinite(parsed)) onChange(trimmed)
      return
    }
    const parsed = Number(trimmed)
    if (Number.isFinite(parsed)) onChange(parsed)
  }
  return (
    <Field>
      {label ? <FieldLabel htmlFor={id}>{label}</FieldLabel> : null}
      <Input
        id={id}
        value={text}
        placeholder="0 or 5%"
        onChange={(event) => commit(event.target.value)}
        onBlur={() => setText(lastValue)}
      />
    </Field>
  )
}

export function PercentField({
  label,
  value,
  onChange,
}: {
  label?: string
  value: number | string | null
  onChange: (value: number | string | null) => void
}) {
  const valueString = value === null ? "" : String(value)
  const [text, setText] = useState(valueString)
  const [lastValue, setLastValue] = useState(valueString)
  if (valueString !== lastValue) {
    setLastValue(valueString)
    setText(valueString)
  }
  const commit = (next: string) => {
    setText(next)
    const trimmed = next.trim()
    if (trimmed === "") {
      onChange(null)
      return
    }
    if (trimmed.endsWith("%")) {
      const parsed = Number(trimmed.slice(0, -1))
      if (Number.isFinite(parsed)) onChange(trimmed)
      return
    }
    const parsed = Number(trimmed)
    if (Number.isFinite(parsed)) onChange(parsed)
  }
  return (
    <Field>
      {label ? <FieldLabel>{label}</FieldLabel> : null}
      <Input
        value={text}
        placeholder="0 or 110%"
        onChange={(event) => commit(event.target.value)}
        onBlur={() => setText(lastValue)}
      />
    </Field>
  )
}

export function AxisFields({
  label,
  value,
  onChange,
  nullable = true,
  step = 0.1,
}: {
  label?: string
  value: AxesValues
  onChange: (value: AxesValues) => void
  nullable?: boolean
  step?: number
}) {
  return (
    <Field>
      {label ? <FieldLabel>{label}</FieldLabel> : null}
      <div className="grid grid-cols-3 gap-2">
        {AXES.map((axis) => (
          <NumberField
            key={axis}
            label={axis.toUpperCase()}
            value={value[axis]}
            step={step}
            nullable={nullable}
            onChange={(next) => {
              if (next === null && !nullable) return
              onChange({ ...value, [axis]: next })
            }}
          />
        ))}
      </div>
    </Field>
  )
}

export function LimitAxisFields({
  label,
  value,
  onChange,
}: {
  label?: string
  value: Limit3D
  onChange: (value: Limit3D) => void
}) {
  return (
    <Field>
      {label ? <FieldLabel>{label}</FieldLabel> : null}
      <div className="grid grid-cols-3 gap-2">
        {AXES.map((axis) => (
          <LimitField
            key={axis}
            label={axis.toUpperCase()}
            value={value[axis]}
            onChange={(next) => onChange({ ...value, [axis]: next })}
          />
        ))}
      </div>
    </Field>
  )
}

export function PercentAxisFields({
  label,
  value,
  onChange,
}: {
  label?: string
  value: PercentAxes
  onChange: (value: PercentAxes) => void
}) {
  return (
    <Field>
      {label ? <FieldLabel>{label}</FieldLabel> : null}
      <div className="grid grid-cols-3 gap-2">
        {AXES.map((axis) => (
          <PercentField
            key={axis}
            label={axis.toUpperCase()}
            value={value[axis] ?? null}
            onChange={(next) => onChange({ ...value, [axis]: next })}
          />
        ))}
      </div>
    </Field>
  )
}

export function TextField({
  label,
  value,
  onChange,
  placeholder,
}: {
  label?: string
  value: string
  onChange: (value: string) => void
  placeholder?: string
}) {
  const id = useId()
  return (
    <Field>
      {label ? <FieldLabel htmlFor={id}>{label}</FieldLabel> : null}
      <Input
        id={id}
        value={value}
        placeholder={placeholder}
        onChange={(event) => onChange(event.target.value)}
      />
    </Field>
  )
}

export function SelectField({
  label,
  value,
  options,
  onChange,
  description,
  disabled,
}: {
  label?: string
  value: string
  options: SelectOption[]
  onChange: (value: string) => void
  description?: string
  disabled?: boolean
}) {
  const items = options.some((option) => option.value === value)
    ? options
    : [{ value, label: value || "Select..." }, ...options]
  return (
    <Field data-disabled={disabled || undefined}>
      {label ? <FieldLabel>{label}</FieldLabel> : null}
      <Select
        items={items}
        value={value}
        onValueChange={(next) => {
          if (typeof next === "string") onChange(next)
        }}
        disabled={disabled}
      >
        <SelectTrigger className="w-full" aria-label={label}>
          <SelectValue />
        </SelectTrigger>
        <SelectContent>
          <SelectGroup>
            {items.map((option) => (
              <SelectItem key={option.value} value={option.value}>
                {option.label}
              </SelectItem>
            ))}
          </SelectGroup>
        </SelectContent>
      </Select>
      {description ? <FieldDescription>{description}</FieldDescription> : null}
    </Field>
  )
}

export function SwitchField({
  label,
  checked,
  onChange,
  description,
}: {
  label: string
  checked: boolean
  onChange: (checked: boolean) => void
  description?: string
}) {
  return (
    <Field orientation="horizontal" className="items-center justify-between gap-3">
      <div className="flex flex-col gap-1">
        <FieldLabel>{label}</FieldLabel>
        {description ? <FieldDescription>{description}</FieldDescription> : null}
      </div>
      <Switch checked={checked} onCheckedChange={(next) => onChange(next)} />
    </Field>
  )
}

export function CheckListField({
  label,
  options,
  selected,
  onChange,
  emptyText,
}: {
  label: string
  options: string[]
  selected: string[]
  onChange: (next: string[]) => void
  emptyText?: string
}) {
  const missing = selected.filter((item) => !options.includes(item))
  const toggle = (name: string, checked: boolean) => {
    if (checked) {
      onChange([...selected.filter((item) => item !== name), name])
    } else {
      onChange(selected.filter((item) => item !== name))
    }
  }
  return (
    <Field>
      <FieldLabel>{label}</FieldLabel>
      {options.length === 0 && missing.length === 0 ? (
        <FieldDescription>{emptyText ?? "No items available"}</FieldDescription>
      ) : (
        <div className="flex flex-col gap-1.5">
          {options.map((option) => (
            <div key={option} className="flex items-center gap-2 text-sm">
              <Checkbox
                checked={selected.includes(option)}
                onCheckedChange={(checked) => toggle(option, checked)}
              />
              <span className="truncate">{option}</span>
            </div>
          ))}
        </div>
      )}
      {missing.length > 0 ? (
        <FieldDescription>Missing references: {missing.join(", ")}</FieldDescription>
      ) : null}
    </Field>
  )
}