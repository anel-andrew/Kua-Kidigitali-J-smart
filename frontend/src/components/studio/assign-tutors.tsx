"use client";

import { useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { Users } from "@/components/icons";
import { api } from "@/lib/api";
import { useApi } from "@/lib/hooks";
import { tr } from "@/lib/i18n";
import { errorText } from "@/lib/sw";
import type { Paged, User } from "@/lib/types";
import { ErrorState } from "@/components/states";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle, DialogTrigger } from "@/components/ui/dialog";

/** Super admin only. Opens with the course's current tutors ticked; saving replaces the list. */
export function AssignTutors({ courseId }: { courseId: string }) {
  const [open, setOpen] = useState(false);
  const users = useApi<Paged<User>>("/users", { page_size: 100 }, { enabled: open });
  const tutors = users.data?.items.filter((u) => u.role === "tutor" && u.active) ?? [];
  const queryClient = useQueryClient();
  const current = useApi<User[]>(`/courses/${courseId}/tutors`, undefined, { enabled: open });
  // Null until the admin changes a tick; until then the ticks mirror the saved assignment.
  const [edited, setEdited] = useState<string[] | null>(null);
  const picked = edited ?? current.data?.map((u) => u.id) ?? [];
  const setPicked = setEdited;
  const [busy, setBusy] = useState(false);

  async function save() {
    setBusy(true);
    try {
      await api<User[]>(`/courses/${courseId}/tutors`, { method: "PUT", body: { tutor_ids: picked } });
      setEdited(null);
      queryClient.invalidateQueries({ queryKey: [`/courses/${courseId}/tutors`] });
      toast.success(tr("Wakufunzi wa kozi wamewekwa.", "The course's tutors have been set."));
      setOpen(false);
    } catch (e) {
      toast.error(errorText(e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild>
        <Button variant="outline" className="h-11 px-4">
          <Users /> {tr("Wakufunzi", "Tutors")}
        </Button>
      </DialogTrigger>
      <DialogContent onInteractOutside={(e) => e.preventDefault()} className="sm:max-w-md">
        <DialogHeader>
          <DialogTitle className="font-heading text-xl text-usiku">{tr("Kabidhi wakufunzi", "Assign tutors")}</DialogTitle>
          <DialogDescription>
            {tr(
              "Wakufunzi wenye tiki ndio wanaosimamia kozi hii, kwa matoleo yake yote.",
              "The ticked tutors manage this course, across all its editions.",
            )}
          </DialogDescription>
        </DialogHeader>
        {users.isError || current.isError ? (
          <ErrorState error={users.error ?? current.error} retry={() => (users.refetch(), current.refetch())} />
        ) : users.isPending || current.isPending ? (
          <Skeleton className="h-24 w-full" />
        ) : tutors.length === 0 ? (
          <p className="text-sm text-muted-foreground">
            {tr("Hakuna mkufunzi mwenye akaunti inayotumika. Fungua akaunti kwenye Watumiaji.", "There is no tutor with an active account. Create one under Users.")}
          </p>
        ) : (
          <ul className="max-h-72 space-y-1 overflow-y-auto">
            {tutors.map((u) => (
              <li key={u.id}>
                <label className="flex cursor-pointer items-center gap-3 rounded-lg px-2 py-2 hover:bg-muted">
                  <input
                    type="checkbox"
                    className="size-4 accent-[var(--primary)]"
                    checked={picked.includes(u.id)}
                    onChange={(e) => setPicked(e.target.checked ? [...picked, u.id] : picked.filter((i) => i !== u.id))}
                  />
                  <span>
                    <span className="block font-medium">{u.name}</span>
                    <span className="block text-sm text-muted-foreground">{u.email}</span>
                  </span>
                </label>
              </li>
            ))}
          </ul>
        )}
        <DialogFooter>
          <Button className="h-11 px-5" loading={busy} disabled={busy || users.isPending || current.isPending || edited === null} onClick={save}>
            {busy
              ? tr("Inahifadhi...", "Saving...")
              : picked.length === 0
                ? tr("Ondoa wakufunzi wote", "Remove all tutors")
                : tr(`Kabidhi wakufunzi ${picked.length}`, picked.length === 1 ? "Assign 1 tutor" : `Assign ${picked.length} tutors`)}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
