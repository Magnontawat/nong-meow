import type { Item, ItemInput } from "@/features/items/types";

/**
 * In-memory mock database.
 * Data resets when the server restarts. Replace this file with a real DB
 * (Prisma, Drizzle, ...) and keep the same function signatures.
 */
const globalForDb = globalThis as unknown as { __items?: Item[] };

const items: Item[] = (globalForDb.__items ??= [
  {
    id: crypto.randomUUID(),
    name: "Sample item",
    description: "This is a mock record.",
    status: "active",
    createdAt: new Date().toISOString(),
  },
]);

export async function listItems(): Promise<Item[]> {
  return [...items].sort((a, b) => b.createdAt.localeCompare(a.createdAt));
}

export async function getItem(id: string): Promise<Item | undefined> {
  return items.find((i) => i.id === id);
}

export async function createItem(input: ItemInput): Promise<Item> {
  const item: Item = {
    ...input,
    id: crypto.randomUUID(),
    createdAt: new Date().toISOString(),
  };
  items.push(item);
  return item;
}

export async function updateItem(
  id: string,
  input: ItemInput,
): Promise<Item | undefined> {
  const item = items.find((i) => i.id === id);
  if (item) Object.assign(item, input);
  return item;
}

export async function deleteItem(id: string): Promise<boolean> {
  const index = items.findIndex((i) => i.id === id);
  if (index === -1) return false;
  items.splice(index, 1);
  return true;
}
