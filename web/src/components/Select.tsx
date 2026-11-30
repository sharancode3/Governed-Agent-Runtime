import { useId, type SelectHTMLAttributes } from "react";

export interface SelectOption {
  value: string;
  label: string;
  disabled?: boolean;
}

export interface SelectProps extends SelectHTMLAttributes<HTMLSelectElement> {
  label: string;
  options: readonly SelectOption[];
  helpText?: string;
  errorText?: string;
  contrast?: boolean;
  inlineLabel?: boolean;
}

export function Select({
  label,
  options,
  helpText,
  errorText,
  contrast = false,
  inlineLabel = false,
  id,
  className = "",
  ...rest
}: SelectProps) {
  const autoId = useId();
  const selectId = id ?? autoId;
  const helpId = helpText ? `${selectId}-help` : undefined;
  const errorId = errorText ? `${selectId}-error` : undefined;
  const describedBy = [helpId, errorId].filter(Boolean).join(" ") || undefined;

  return (
    <div
      className={`gar-field ${inlineLabel ? "gar-field-inline" : ""} ${className}`.trim()}
    >
      <label className="gar-field-label" htmlFor={selectId}>
        {label}
      </label>
      <select
        id={selectId}
        className={`gar-select ${contrast ? "gar-select-contrast" : ""}`.trim()}
        aria-invalid={Boolean(errorText) || undefined}
        aria-describedby={describedBy}
        {...rest}
      >
        {options.map((opt) => (
          <option key={opt.value} value={opt.value} disabled={opt.disabled}>
            {opt.label}
          </option>
        ))}
      </select>
      {helpText ? (
        <span id={helpId} className="gar-field-help">
          {helpText}
        </span>
      ) : null}
      {errorText ? (
        <span id={errorId} className="gar-field-error" role="alert">
          {errorText}
        </span>
      ) : null}
    </div>
  );
}
