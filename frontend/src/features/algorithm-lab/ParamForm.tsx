import { zodResolver } from "@hookform/resolvers/zod";
import { Play } from "lucide-react";
import { useEffect } from "react";
import { useForm, useWatch, type FieldValues, type Resolver } from "react-hook-form";
import { Button } from "@/components/ui/button";
import { Field, Input, Select } from "@/components/ui/fields";
import { ALGORITHMS, SCHEMAS, type Algorithm, type AnyParams } from "./params";

interface Spec {
  name: string;
  label: string;
  hint?: string;
  options?: [string, string][];
  step?: string;
}

const METRICS: [string, string][] = [
  ["euclidean", "Euclidean"],
  ["manhattan", "Manhattan"],
  ["cosine", "Cosine"],
];

const FIELDS: Record<Algorithm, Spec[]> = {
  kmeans: [
    { name: "k", label: "Clusters (k)" },
    { name: "init", label: "Initialisation", options: [["k-means++", "k-means++"], ["random", "Random rows"]] },
    { name: "n_init", label: "Initialisations", hint: "The best of this many starts is kept." },
    { name: "max_iter", label: "Maximum iterations" },
    { name: "tol", label: "Tolerance", step: "any", hint: "Relative to the mean feature variance." },
    { name: "random_state", label: "Random seed" },
  ],
  dbscan: [
    { name: "eps", label: "Epsilon (ε)", step: "any", hint: "Neighbourhood radius in the preprocessed space." },
    { name: "min_samples", label: "Minimum samples", hint: "Counts the point itself." },
    { name: "metric", label: "Distance", options: METRICS },
  ],
  hierarchical: [
    { name: "n_clusters", label: "Clusters" },
    { name: "linkage", label: "Linkage", options: [["ward", "Ward"], ["complete", "Complete"], ["average", "Average"], ["single", "Single"]] },
    { name: "metric", label: "Distance", options: METRICS },
  ],
};

interface Props {
  algorithm: Algorithm;
  initial: AnyParams;
  disabled: boolean;
  onChange: (params: AnyParams | null) => void;
  /** Omit when another control submits the experiment. */
  onRun?: (params: AnyParams) => void;
}

export function ParamForm({ algorithm, initial, disabled, onChange, onRun }: Props) {
  const schema = SCHEMAS[algorithm];
  const form = useForm<FieldValues>({
    resolver: zodResolver(schema) as unknown as Resolver<FieldValues>,
    defaultValues: initial,
    mode: "onChange",
  });
  const values = useWatch({ control: form.control });
  const serialised = JSON.stringify(values);

  useEffect(() => {
    const parsed = schema.safeParse(form.getValues());
    onChange(parsed.success ? parsed.data : null);
  }, [serialised, schema, form, onChange]);

  const ward = algorithm === "hierarchical" && values.linkage === "ward";

  return (
    <form
      noValidate
      aria-label={`${ALGORITHMS.find((a) => a.value === algorithm)!.label} parameters`}
      className="space-y-3"
      onSubmit={form.handleSubmit((data) => onRun?.(data as AnyParams))}
    >
      {FIELDS[algorithm].map((spec) => (
        <Field
          key={spec.name}
          label={spec.label}
          hint={spec.name === "metric" && ward ? "Ward works only with Euclidean distance." : spec.hint}
          error={form.formState.errors[spec.name]?.message as string | undefined}
        >
          {(props) =>
            spec.options ? (
              <Select {...props} {...form.register(spec.name, { deps: spec.name === "linkage" ? ["metric"] : undefined })}>
                {spec.options.map(([value, label]) => (
                  <option key={value} value={value} disabled={ward && spec.name === "metric" && value !== "euclidean"}>
                    {label}
                  </option>
                ))}
              </Select>
            ) : (
              <Input {...props} type="number" step={spec.step ?? "1"} {...form.register(spec.name, { valueAsNumber: true })} />
            )
          }
        </Field>
      ))}
      {onRun && (
        <Button type="submit" className="w-full" disabled={disabled}>
          <Play aria-hidden className="size-4" />
          Run clustering
        </Button>
      )}
    </form>
  );
}
