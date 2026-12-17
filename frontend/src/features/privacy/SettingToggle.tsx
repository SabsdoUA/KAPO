import { useId } from 'react';

export function SettingToggle({
  label,
  description,
  checked,
  disabled,
  onChange,
}: {
  label: string;
  description: string;
  checked: boolean;
  disabled?: boolean;
  onChange: (enabled: boolean) => void;
}) {
  const id = useId();
  return (
    <label className="settings-row settings-toggle">
      <span>
        <strong id={id}>{label}</strong>
        <small id={id + '-description'}>{description}</small>
      </span>
      <input
        type="checkbox"
        aria-labelledby={id}
        aria-describedby={id + '-description'}
        checked={checked}
        disabled={disabled}
        onChange={(event) => onChange(event.target.checked)}
      />
    </label>
  );
}
