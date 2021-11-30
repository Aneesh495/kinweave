export type Mode = 'biological' | 'social';
export type Status = 'accepted' | 'disputed' | 'rejected';
export type Kind = 'biological' | 'adoptive' | 'legal' | 'foster' | 'step' | 'unspecified';
export type Consent = 'unrecorded' | 'permissionRecorded' | 'synthetic';
export interface Provenance { source: string; note: string; consent: Consent; visibility: 'private' | 'demo' }
export interface Person { id: string; name: string; aliases?: string[]; birth?: string; death?: string; place?: string; provenance?: Provenance }
export interface Link { id: string; child: string; parent: string; kind: Kind; status?: Status; alternative?: string; provenance?: Provenance }
export interface Union { id: string; left: string; right: string; date?: string; status?: Status; provenance?: Provenance }
export interface Fact { id: string; person: string; label: string; value: string; date?: string; status?: Status; provenance?: Provenance }
export interface Tree {
    schema: 1; title: string; people: Person[]; links?: Link[]; unions?: Union[]; facts?: Fact[];
    gedcomOriginal?: string | null; gedcomUnmapped?: string[];
}
export interface Path {
    ancestor: string; left: string[]; right: string[]; relation: string; degree: number | null; removed: number;
    sharedBranchParentage: 'twoShared' | 'oneOfTwoShared' | 'unresolved' | null;
}
export interface Pair {
    left: string; right: string; mode: Mode; paths: Path[]; lcas: string[]; couples: string[][];
    primary: string | null; affinity: string | null; parallelFirstCousinBranches: number; commonAncestors: number; truncated: boolean; disputedAncestralLinks: number;
}
export interface Coefficient { phi: number; leftInbreeding: number; rightInbreeding: number; modeledPeople: number; unknownParentSlots: number }
export interface Cases {
    cases: Array<{ assumed: string[]; relationships: string[]; pathSearchTruncated: boolean; occurrences: number; kinshipPhi: number | null }>;
    invalidCases: number; attempted: number; method: 'enumeration' | 'boundedSample'; truncated: boolean;
    kinshipRange: { minimumPhi: number; maximumPhi: number; evaluatedDistinctCases: number; exactForDeclaredAlternatives: boolean } | null;
}
export type AnswerValue = 'yes' | 'no' | 'skip';
export interface Answer { key: string; value: AnswerValue; group?: string }
export interface Assessment {
    population: string; disposition: string; reason: string; confidenceSet: string[]; credibleMass: number; answered: number;
    candidates: Array<{ key: string; label: string; weight: number; against: { key: string; answer: AnswerValue; weightDrop: number } | null }>;
    question: { key: string; prompt: string; rationale: string; gainPerBurden: number; burden: number } | null;
}
