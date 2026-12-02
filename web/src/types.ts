export interface EvidenceItem {
  question_id: string;
  quote: string;
  platform: string;
  verified: boolean;
}

export interface TraitScore {
  name: string;
  description?: string;
  average: number | null;
  answers: number;
  total_items?: number;
  abstained?: number;
  coverage?: number;
  label?: string;
  evidence?: EvidenceItem[];
}

export interface InstrumentReport {
  slug: string;
  name: string;
  description?: string;
  citation?: string;
  source_url?: string;
  evaluated: boolean;
  type: string | null;
  summary_code?: string | null;
  type_declared?: boolean;
  traits: Record<string, TraitScore>;
}

export interface AccountNode {
  id: number;
  platform: string;
  username: string;
  display_name: string;
  url: string;
  depth: number;
  discovered_via: string;
  parent_id: number | null;
  confidence: number;
  signals: string[];
  children?: AccountNode[];
}

export interface ReportPayload {
  mode?: string;
  ephemeral?: boolean;
  generated_at?: string;
  disclaimer?: string;
  target: {
    id: number;
    username: string;
    status: string;
    attempts: number;
    last_error: string;
    created_at: string;
    snapshots_count?: number;
  };
  instruments: InstrumentReport[];
  accounts: AccountNode[];
  account_tree: AccountNode[];
}

export interface TargetSummary {
  id: number;
  username: string;
  status: string;
  attempts: number;
  last_error: string;
  created_at: string;
  accounts_count: number;
  instruments_count: number;
  snapshots_count: number;
}

export interface BankSummary {
  slug: string;
  name: string;
  description: string;
  citation: string;
  source_url: string;
  trait_count: number;
  item_count: number;
}

export interface BankItem {
  id: string;
  trait: string;
  text: string;
  reverse_scored?: boolean;
  min_score?: number;
  max_score?: number;
}

export interface BankDetail {
  framework: {
    slug: string;
    name: string;
    description?: string;
    citation?: string;
    source_url?: string;
  };
  traits: Array<{
    slug: string;
    name: string;
    description?: string;
    high_label?: string;
    low_label?: string;
  }>;
  items: BankItem[];
}
