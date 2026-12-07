/** Choose data: upload a file, create a labelled sample, or pick an earlier upload. */
import { FileUp, Trash2 } from "lucide-react";
import { useState, type FormEvent } from "react";
import { ErrorNotice, Loading, Warnings } from "@/components/feedback/messages";
import { Button } from "@/components/ui/button";
import { Checkbox, Field, Input, Select } from "@/components/ui/fields";
import { Panel } from "@/components/ui/layout";
import { ApiError } from "@/lib/api/client";
import {
  useCreateSample,
  useDatasets,
  useDeleteDataset,
  useSamples,
  useUpload,
  type CsvOptions,
} from "@/lib/api/datasets";
import { useSession } from "@/lib/api/session";
import { formatCount } from "@/lib/format";
import { useWorkspace } from "@/stores/workspace";

export function UploadForm({ onDone }: { onDone?: () => void }) {
  const [file, setFile] = useState<File | null>(null);
  const [options, setOptions] = useState<CsvOptions>({});
  const upload = useUpload();
  const select = useWorkspace((s) => s.selectDataset);
  const limit = useSession().data?.data.limits.max_upload_bytes;
  const tooLarge = file !== null && limit !== undefined && file.size > limit;

  function submit(event: FormEvent) {
    event.preventDefault();
    if (!file || tooLarge) return;
    upload.mutate(
      { file, options },
      {
        onSuccess: (response) => {
          select(response.data.id);
          onDone?.();
        },
      },
    );
  }

  const set = (patch: CsvOptions) => setOptions((o) => ({ ...o, ...patch }));
  const code = upload.error instanceof ApiError ? upload.error.code : null;

  return (
    <form onSubmit={submit} className="space-y-3">
      <Field
        label="Data file"
        hint={limit ? `CSV, TSV or Excel (.xlsx), up to ${Math.round(limit / 1_048_576)} MB.` : undefined}
        error={tooLarge ? "This file is larger than the upload limit." : undefined}
      >
        {(props) => (
          <input
            {...props}
            type="file"
            accept=".csv,.tsv,.txt,.xlsx"
            onChange={(e) => {
              setFile(e.target.files?.[0] ?? null);
              upload.reset();
            }}
            className="block w-full rounded-control border border-dashed border-border bg-bg p-3 file:mr-3 file:rounded-control file:border-0 file:bg-elevated file:px-3 file:py-1 file:text-text"
          />
        )}
      </Field>
      <details>
        <summary className="cursor-pointer text-xs text-muted">Reading options</summary>
        <div className="mt-3 grid gap-3 sm:grid-cols-3">
          <Field label="Delimiter">
            {(props) => (
              <Select {...props} value={options.delimiter ?? ""} onChange={(e) => set({ delimiter: (e.target.value || undefined) as CsvOptions["delimiter"] })}>
                <option value="">Detect</option>
                <option value=",">Comma</option>
                <option value=";">Semicolon</option>
                <option value={"\t"}>Tab</option>
                <option value="|">Pipe</option>
              </Select>
            )}
          </Field>
          <Field label="Decimal mark">
            {(props) => (
              <Select {...props} value={options.decimal ?? ""} onChange={(e) => set({ decimal: (e.target.value || undefined) as CsvOptions["decimal"] })}>
                <option value="">Detect</option>
                <option value=".">Point</option>
                <option value=",">Comma</option>
              </Select>
            )}
          </Field>
          <Field label="Encoding">
            {(props) => (
              <Select {...props} value={options.encoding ?? ""} onChange={(e) => set({ encoding: e.target.value || undefined })}>
                <option value="">UTF-8</option>
                <option value="cp1252">Windows-1252</option>
                <option value="latin-1">Latin-1</option>
                <option value="utf-16">UTF-16</option>
              </Select>
            )}
          </Field>
        </div>
        <div className="mt-3 max-w-xs">
          <Field label="Excel sheet name" hint="Leave empty for the first sheet.">
            {(props) => <Input {...props} value={options.sheet ?? ""} onChange={(e) => set({ sheet: e.target.value || undefined })} />}
          </Field>
        </div>
        <div className="mt-3">
          <Checkbox
            label="Rename duplicate column names"
            checked={options.rename_duplicates ?? false}
            onChange={(e) => set({ rename_duplicates: e.target.checked })}
          />
        </div>
      </details>
      {upload.error && (
        <ErrorNotice error={upload.error}>
          {(code === "INVALID_ENCODING" || code === "DUPLICATE_COLUMNS" || code === "UNKNOWN_SHEET") && (
            <p className="text-muted">Change the reading options above, then upload again.</p>
          )}
        </ErrorNotice>
      )}
      {upload.data && <Warnings items={upload.data.warnings} />}
      <Button type="submit" disabled={!file || tooLarge || upload.isPending}>
        <FileUp aria-hidden className="size-4" />
        {upload.isPending ? "Reading…" : "Upload"}
      </Button>
    </form>
  );
}

export function SampleList({ onDone }: { onDone?: () => void }) {
  const samples = useSamples();
  const create = useCreateSample();
  const select = useWorkspace((s) => s.selectDataset);

  if (samples.isPending) return <Loading />;
  if (samples.isError) return <ErrorNotice error={samples.error} />;
  return (
    <div className="space-y-2">
      {create.error && <ErrorNotice error={create.error} />}
      <ul className="divide-y divide-border">
        {samples.data.data.items.map((sample) => (
          <li key={sample.name} className="flex items-center justify-between gap-3 py-2">
            <div>
              <p className="font-medium">
                {sample.title} <span className="rounded bg-elevated px-1.5 text-xs text-cyan">sample</span>
              </p>
              <p className="text-xs text-muted">{sample.description}</p>
            </div>
            <Button
              variant="secondary"
              size="sm"
              disabled={create.isPending}
              aria-label={`Use ${sample.title}`}
              onClick={() =>
                create.mutate(sample.name, {
                  onSuccess: (response) => {
                    select(response.data.id);
                    onDone?.();
                  },
                })
              }
            >
              Use
            </Button>
          </li>
        ))}
      </ul>
    </div>
  );
}

function Uploaded({ onDone }: { onDone?: () => void }) {
  const datasets = useDatasets();
  const remove = useDeleteDataset();
  const { datasetId, selectDataset, forgetDataset } = useWorkspace();
  const items = datasets.data?.data.items ?? [];
  if (items.length === 0) return <p className="text-muted">Nothing uploaded in this session yet.</p>;
  return (
    <ul className="divide-y divide-border">
      {items.map((item) => (
        <li key={item.id} className="flex flex-wrap items-center justify-between gap-2 py-2">
          <div>
            <p className="font-medium">{item.name}</p>
            <p className="text-xs text-muted">
              {formatCount(item.n_rows)} rows × {item.n_columns} columns · deleted{" "}
              {new Date(item.expires_at).toLocaleString()} if unused
            </p>
          </div>
          <div className="flex gap-2">
            <Button
              variant="secondary"
              size="sm"
              disabled={item.id === datasetId}
              onClick={() => {
                selectDataset(item.id);
                onDone?.();
              }}
            >
              {item.id === datasetId ? "Selected" : "Select"}
            </Button>
            <Button
              variant="secondary"
              size="sm"
              aria-label={`Delete ${item.name}`}
              onClick={() => remove.mutate(item.id, { onSuccess: () => forgetDataset(item.id) })}
            >
              <Trash2 aria-hidden className="size-3.5" />
            </Button>
          </div>
        </li>
      ))}
    </ul>
  );
}

export function DatasetSource({ onDone }: { onDone?: () => void }) {
  return (
    <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
      <Panel title="Upload your data">
        <UploadForm onDone={onDone} />
      </Panel>
      <Panel title="Or start from a sample">
        <SampleList onDone={onDone} />
      </Panel>
      <Panel title="Datasets in this session" className="lg:col-span-2">
        <Uploaded onDone={onDone} />
      </Panel>
    </div>
  );
}
