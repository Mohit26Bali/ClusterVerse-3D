import type { Algorithm } from "@/features/algorithm-lab/params";
import { DBSCANSimulator } from "./DBSCANSimulator";
import { HierarchicalSimulator } from "./HierarchicalSimulator";
import { KMeansSimulator } from "./KMeansSimulator";
import type { SimulatorProps } from "./shared";

const SIMULATORS = { kmeans: KMeansSimulator, dbscan: DBSCANSimulator, hierarchical: HierarchicalSimulator };

export function LearnPanel({ algorithm, ...props }: SimulatorProps & { algorithm: Algorithm }) {
  const Simulator = SIMULATORS[algorithm];
  return <Simulator key={`${props.data.dataset_id}:${algorithm}`} {...props} />;
}
