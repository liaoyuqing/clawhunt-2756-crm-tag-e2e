export interface Tag {
  id: string;
  group_key: string;
  name: string;
  active: boolean;
  sort_order: number;
  description: string;
  usage_count?: number;
}

export interface TagGroup {
  group_key: string;
  label: string;
  tags: Tag[];
}

export interface Company {
  id: string;
  code: string;
  name: string;
  city: string;
  member_level: string;
  industry: string;
  headcount: number;
  tags: Tag[];
  updated_at: string;
}

export interface CompanyPage {
  items: Company[];
  total: number;
  page: number;
  page_size: number;
  applied_tags: string[];
}

export interface TimelineEvent {
  id: string;
  company_id: string;
  event_type: string;
  action: string;
  actor: string;
  group_key: string;
  tag_name: string;
  before_value: string[];
  after_value: string[];
  before_text: string;
  after_text: string;
  summary: string;
  occurred_at: string;
}
