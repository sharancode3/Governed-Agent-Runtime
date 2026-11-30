import type { ButtonHTMLAttributes, ReactNode, Ref } from "react";

export type ButtonVariant = "primary" | "secondary" | "danger" | "ghost";

export interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: ButtonVariant;
  iconOnly?: boolean;
  disabledReason?: string;
  ref?: Ref<HTMLButtonElement>;
  children: ReactNode;
}

export function Button({
  variant = "primary",
  iconOnly = false,
  disabledReason,
  disabled,
  className = "",
  type = "button",
  title,
  ref,
  children,
  ...rest
}: ButtonProps) {
  const classes = [
    "gar-btn",
    `gar-btn-${variant}`,
    iconOnly ? "gar-btn-icon" : "",
    className,
  ]
    .filter(Boolean)
    .join(" ");

  return (
    <button
      ref={ref}
      type={type}
      className={classes}
      disabled={disabled}
      title={disabled && disabledReason ? disabledReason : title}
      {...rest}
    >
      {children}
    </button>
  );
}
