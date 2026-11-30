import { useId, type InputHTMLAttributes } from "react";

export interface TextFieldProps extends InputHTMLAttributes<HTMLInputElement> {
  label: string;
  helpText?: string;
  errorText?: string;
  contrast?: boolean;
}

export function TextField({
  label,
  helpText,
  errorText,
  contrast = false,
  id,
  className = "",
  ...rest
}: TextFieldProps) {
  const autoId = useId();
  const fieldId = id ?? autoId;
  const helpId = helpText ? `${fieldId}-help` : undefined;
  const errorId = errorText ? `${fieldId}-error` : undefined;
  const describedBy = [helpId, errorId].filter(Boolean).join(" ") || undefined;

  return (
    <div className={`gar-field ${className}`.trim()}>
      <label className="gar-field-label" htmlFor={fieldId}>
        {label}
      </label>
      <input
        id={fieldId}
        className={`gar-input ${contrast ? "gar-input-contrast" : ""}`.trim()}
        aria-invalid={Boolean(errorText) || undefined}
        aria-describedby={describedBy}
        {...rest}
      />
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
