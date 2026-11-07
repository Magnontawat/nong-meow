export type ItemStatus = "active" | "inactive";

export interface Item {
  id: string;
  name: string;
  description: string;
  status: ItemStatus;
  createdAt: string;
}

export type ItemInput = Pick<Item, "name" | "description" | "status">;
