import { useState } from 'react';
import type { NotificationPreferences } from '../../app/api/generated';
import type { Strings } from '../../app/messages';

type Schedule = Pick<
  NotificationPreferences,
  'match_frequency' | 'match_interval_minutes' | 'match_time'
>;

export function MatchSchedule({
  schedule,
  t,
  save,
}: {
  schedule: Schedule;
  t: Strings;
  save: (change: Partial<Schedule>) => void;
}) {
  const [invalid, setInvalid] = useState(false);
  const modes = [
    ['instant', t.frequencyInstant, t.instantHint],
    ['interval', t.frequencyInterval, t.intervalHint],
    ['daily', t.frequencyDaily, t.dailyHint],
  ] as const;
  return (
    <div
      className="settings-row alert-schedule"
      role="radiogroup"
      aria-labelledby="settings-frequency"
    >
      <strong id="settings-frequency">{t.checkFrequency}</strong>
      {modes.map(([mode, label, hint]) => {
        const selected = schedule.match_frequency === mode;
        return (
          <div key={mode} className="alert-mode">
            <label>
              <input
                type="radio"
                name="match-frequency"
                checked={selected}
                aria-label={label}
                onChange={() => {
                  setInvalid(false);
                  save({ match_frequency: mode });
                }}
              />
              <span>
                <strong>{label}</strong>
                <small>{hint}</small>
              </span>
            </label>
            {mode === 'instant' && (
              <span className="alert-instant">{t.instantValue}</span>
            )}
            {mode === 'interval' && (
              <span className="alert-minutes">
                <input
                  className="input"
                  type="number"
                  inputMode="numeric"
                  min={5}
                  max={1440}
                  disabled={!selected}
                  aria-label={t.deliveryInterval}
                  aria-invalid={invalid}
                  defaultValue={schedule.match_interval_minutes}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter') e.currentTarget.blur();
                  }}
                  onBlur={(e) => {
                    const minutes = e.currentTarget.valueAsNumber;
                    if (
                      !Number.isInteger(minutes) ||
                      minutes < 5 ||
                      minutes > 1440
                    ) {
                      setInvalid(true);
                      e.currentTarget.value = String(
                        schedule.match_interval_minutes,
                      );
                      return;
                    }
                    setInvalid(false);
                    if (minutes !== schedule.match_interval_minutes)
                      save({ match_interval_minutes: minutes });
                  }}
                />{' '}
                <span>min</span>
              </span>
            )}
            {mode === 'daily' && (
              <input
                className="input"
                type="time"
                aria-label={t.deliveryTime}
                disabled={!selected}
                defaultValue={schedule.match_time}
                onKeyDown={(e) => {
                  if (e.key === 'Enter') e.currentTarget.blur();
                }}
                onBlur={(e) => {
                  const time = e.currentTarget.value;
                  if (!time) e.currentTarget.value = schedule.match_time;
                  else if (time !== schedule.match_time)
                    save({ match_time: time });
                }}
              />
            )}
          </div>
        );
      })}
      {invalid && <small role="alert">{t.intervalError}</small>}
    </div>
  );
}
