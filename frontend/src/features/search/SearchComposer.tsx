import {
  useEffect,
  useLayoutEffect,
  useRef,
  useState,
  type RefObject,
} from 'react';
import type { Locale } from '../../locales';

const imageTypes = ['image/jpeg', 'image/png', 'image/webp'];
const maxBytes = 4 * 1024 * 1024;
const maxPhotos = 3;

function Preview({
  file,
  remove,
  label,
}: {
  file: File;
  remove: () => void;
  label: string;
}) {
  const [url, setUrl] = useState('');
  useEffect(() => {
    const preview = URL.createObjectURL(file);
    setUrl(preview);
    return () => URL.revokeObjectURL(preview);
  }, [file]);
  return (
    <li>
      {url && <img src={url} alt={file.name} />}
      <button
        type="button"
        onClick={remove}
        aria-label={label + ' ' + file.name}
      >
        ×
      </button>
    </li>
  );
}

export function SearchComposer({
  locale,
  sellerMode = false,
  input,
  term,
  setTerm,
  photos,
  setPhotos,
  pending,
  send,
}: {
  locale: Locale;
  sellerMode?: boolean;
  input: RefObject<HTMLTextAreaElement | null>;
  term: string;
  setTerm: (value: string) => void;
  photos: File[];
  setPhotos: (value: File[]) => void;
  pending: boolean;
  send: () => void;
}) {
  const sk = locale === 'sk';
  const picker = useRef<HTMLInputElement>(null);
  const dragDepth = useRef(0);
  const [dragging, setDragging] = useState(false);
  const [error, setError] = useState('');
  const canSend = !pending && (!!term.trim() || photos.length > 0);

  useLayoutEffect(() => {
    const field = input.current;
    if (!field) return;
    const resize = () => {
      field.style.height = 'auto';
      field.style.height = field.scrollHeight + 'px';
    };
    resize();
    window.addEventListener('resize', resize);
    return () => window.removeEventListener('resize', resize);
  }, [input, term]);

  function add(files: FileList | File[]) {
    if (sellerMode) return;
    const next = [...photos];
    const errors = new Set<string>();
    for (const file of files) {
      if (!imageTypes.includes(file.type))
        errors.add(
          sk
            ? 'Použi obrázok vo formáte JPEG, PNG alebo WebP.'
            : 'Use a JPEG, PNG or WebP image.',
        );
      else if (!file.size || file.size > maxBytes)
        errors.add(
          sk
            ? 'Každý obrázok musí mať najviac 4 MB.'
            : 'Each image must be at most 4 MB.',
        );
      else if (next.length >= maxPhotos)
        errors.add(
          sk
            ? 'Môžeš priložiť najviac 3 obrázky.'
            : 'You can attach up to 3 images.',
        );
      else next.push(file);
    }
    setPhotos(next);
    setError([...errors].join(' '));
    input.current?.focus();
  }

  return (
    <form
      className="search-composer"
      data-dragging={dragging || undefined}
      onSubmit={(event) => {
        event.preventDefault();
        if (canSend) {
          setError('');
          send();
        }
      }}
      onDragEnter={(event) => {
        if (!event.dataTransfer.types.includes('Files')) return;
        event.preventDefault();
        dragDepth.current += 1;
        setDragging(true);
      }}
      onDragOver={(event) => {
        if (event.dataTransfer.types.includes('Files')) event.preventDefault();
      }}
      onDragLeave={() => {
        dragDepth.current = Math.max(0, dragDepth.current - 1);
        if (!dragDepth.current) setDragging(false);
      }}
      onDrop={(event) => {
        if (!event.dataTransfer.files.length) return;
        event.preventDefault();
        dragDepth.current = 0;
        setDragging(false);
        add(event.dataTransfer.files);
      }}
    >
      {photos.length > 0 && (
        <ul
          className="search-composer-previews"
          aria-label={sk ? 'Prílohy' : 'Attachments'}
        >
          {photos.map((file, index) => (
            <Preview
              key={file.name + ':' + file.lastModified + ':' + index}
              file={file}
              label={sk ? 'Odstrániť obrázok' : 'Remove image'}
              remove={() => {
                setPhotos(photos.filter((_, position) => position !== index));
                setError('');
                input.current?.focus();
              }}
            />
          ))}
        </ul>
      )}
      {error && (
        <p role="alert" className="search-composer-error">
          {error}
        </p>
      )}
      <div className="search-composer-row">
        <button
          type="button"
          className="attach"
          disabled={sellerMode}
          aria-label={sk ? 'Pripojiť obrázok' : 'Attach image'}
          onClick={() => picker.current?.click()}
        >
          <img src="/alpha/f7f5d.svg" alt="" />
        </button>
        <input
          ref={picker}
          type="file"
          hidden
          multiple
          accept={imageTypes.join(',')}
          onChange={(event) => {
            if (event.currentTarget.files) add(event.currentTarget.files);
            event.currentTarget.value = '';
          }}
        />
        <textarea
          ref={input}
          rows={1}
          maxLength={sellerMode ? 1508 : 500}
          aria-label={
            sellerMode
              ? sk
                ? 'Otázka pre predajcu'
                : 'Question for seller'
              : sk
                ? 'Hľadať v katalógu'
                : 'Search catalog'
          }
          placeholder={sk ? 'Čo hľadáš?' : 'What should I find?'}
          value={term}
          onChange={(event) => setTerm(event.target.value)}
          onPaste={(event) => {
            const files = [...event.clipboardData.files];
            if (!files.length) {
              for (const item of event.clipboardData.items) {
                const file = item.getAsFile();
                if (file) files.push(file);
              }
            }
            if (!files.length) return;
            if (!event.clipboardData.getData('text/plain'))
              event.preventDefault();
            add(files);
          }}
          onKeyDown={(event) => {
            if (
              event.key === 'Enter' &&
              !event.shiftKey &&
              !event.nativeEvent.isComposing
            ) {
              event.preventDefault();
              event.currentTarget.form?.requestSubmit();
            }
          }}
        />
        <button
          type="submit"
          className="send"
          disabled={!canSend}
          aria-label={
            sellerMode
              ? sk
                ? 'Pripraviť správu'
                : 'Draft message'
              : sk
                ? 'Hľadať'
                : 'Search'
          }
        >
          <img src="/alpha/c6834.svg" alt="" />
        </button>
      </div>
    </form>
  );
}
