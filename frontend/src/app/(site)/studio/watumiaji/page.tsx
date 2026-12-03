"use client";

import { useEffect, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { Search, UserPlus } from "@/components/icons";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { useApi } from "@/lib/hooks";
import { tr } from "@/lib/i18n";
import { ROLE, date, errorText, fieldErrors } from "@/lib/sw";
import type { Paged, User, UserRole } from "@/lib/types";
import { Protected } from "@/components/protected";
import { Empty, ErrorState, FieldError, Page, PageHeader } from "@/components/states";
import { clearOnInput, email as email_, focusFirstInvalid, minLength, problems, required } from "@/lib/validate";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle, DialogTrigger } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Skeleton } from "@/components/ui/skeleton";
import { Switch } from "@/components/ui/switch";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";

const PAGE_SIZE = 20;

function NewUser({ onCreated }: { onCreated: () => void }) {
  const [open, setOpen] = useState(false);
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [role, setRole] = useState<UserRole>("tutor");
  const [busy, setBusy] = useState(false);
  const [errors, setErrors] = useState<Record<string, string>>({});

  async function create(e: React.FormEvent) {
    e.preventDefault();
    const found = problems({
      name: [required(name)],
      email: [required(email), email_(email)],
      password: [required(password), minLength(password, 8)],
    });
    if (Object.keys(found).length > 0) {
      setErrors(found);
      focusFirstInvalid(e.currentTarget);
      return;
    }
    if (password.length < 8) {
      setErrors({ password: tr("Nenosiri liwe na herufi 8 au zaidi.", "The password must be at least 8 characters.") });
      return;
    }
    setBusy(true);
    setErrors({});
    try {
      await api<User>("/users", { method: "POST", body: { name: name.trim(), email: email.trim(), role, password } });
      toast.success(
        tr(
          "Akaunti imefunguliwa. Mpe mhusika nenosiri lake la kuanzia.",
          "Account created. Give the person their starting password.",
        ),
      );
      setOpen(false);
      setName("");
      setEmail("");
      setPassword("");
      onCreated();
    } catch (err) {
      setErrors(fieldErrors(err));
      toast.error(errorText(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild>
        <Button className="h-11 px-4">
          <UserPlus /> {tr("Mtumiaji mpya", "New user")}
        </Button>
      </DialogTrigger>
      <DialogContent onInteractOutside={(e) => e.preventDefault()} className="sm:max-w-md">
        <DialogHeader>
          <DialogTitle className="font-heading text-xl text-usiku">{tr("Fungua akaunti", "Create an account")}</DialogTitle>
          <DialogDescription>
            {tr(
              "Wakufunzi hufunguliwa akaunti hapa. Wanafunzi hujisajili wenyewe.",
              "Tutor accounts are created here. Learners sign up themselves.",
            )}
          </DialogDescription>
        </DialogHeader>
        <form onSubmit={create} onInput={clearOnInput(setErrors)} className="space-y-4" noValidate>
          <div>
            <Label htmlFor="u-name">{tr("Jina kamili", "Full name")}</Label>
            <Input id="u-name" data-field="name" aria-invalid={!!errors.name} aria-describedby="u-name-error" className="mt-1.5 h-11" value={name} onChange={(e) => setName(e.target.value)}  />
            <FieldError id="u-name-error" message={errors.name} />
          </div>
          <div>
            <Label htmlFor="u-email">{tr("Barua pepe", "Email")}</Label>
            <Input id="u-email" data-field="email" aria-invalid={!!errors.email} aria-describedby="u-email-error" type="email" className="mt-1.5 h-11" value={email} onChange={(e) => setEmail(e.target.value)}  />
            <FieldError id="u-email-error" message={errors.email} />
          </div>
          <div>
            <Label htmlFor="u-role">{tr("Aina ya akaunti", "Account type")}</Label>
            <Select value={role} onValueChange={(v) => setRole(v as UserRole)}>
              <SelectTrigger id="u-role" className="mt-1.5 h-11 w-full">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="tutor">{ROLE.tutor}</SelectItem>
                <SelectItem value="super_admin">{ROLE.super_admin}</SelectItem>
                <SelectItem value="learner">{ROLE.learner}</SelectItem>
              </SelectContent>
            </Select>
          </div>
          <div>
            <Label htmlFor="u-pass">{tr("Nenosiri la kuanzia", "Starting password")}</Label>
            <Input id="u-pass" data-field="password" aria-invalid={!!errors.password} aria-describedby="u-pass-error" type="text" autoComplete="off" className="mt-1.5 h-11" value={password} onChange={(e) => setPassword(e.target.value)}  />
            <p className="mt-1 text-sm text-muted-foreground">
              {tr("Herufi 8 au zaidi. Mkabidhi mhusika kwa njia salama.", "At least 8 characters. Pass it to the person securely.")}
            </p>
            <FieldError id="u-pass-error" message={errors.password} />
          </div>
          <DialogFooter>
            <Button type="submit" className="h-11 px-5" loading={busy} disabled={busy}>
              {busy ? tr("Inafungua...", "Creating...") : tr("Fungua akaunti", "Create account")}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}

function Users() {
  const { user: me } = useAuth();
  const queryClient = useQueryClient();
  const [term, setTerm] = useState("");
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(1);
  useEffect(() => {
    const t = setTimeout(() => {
      setSearch(term.trim());
      setPage(1);
    }, 350);
    return () => clearTimeout(t);
  }, [term]);
  const users = useApi<Paged<User>>("/users", { search, page, page_size: PAGE_SIZE });
  const refresh = () => queryClient.invalidateQueries({ queryKey: ["/users"] });
  const pages = users.data ? Math.ceil(users.data.total / PAGE_SIZE) : 0;

  const [toSuspend, setToSuspend] = useState<User | null>(null);
  const [suspending, setSuspending] = useState(false);

  async function setActive(u: User, active: boolean) {
    try {
      await api<User>(`/users/${u.id}`, { method: "PATCH", body: { active } });
      toast.success(
        active
          ? tr(`${u.name} amerejeshewa akaunti.`, `${u.name}'s account has been restored.`)
          : tr(`Akaunti ya ${u.name} imesitishwa.`, `${u.name}'s account has been suspended.`),
      );
      refresh();
    } catch (e) {
      toast.error(errorText(e));
    }
  }

  return (
    <Page>
      <PageHeader
        title={tr("Watumiaji", "Users")}
        lead={tr(
          "Fungua akaunti za wakufunzi na usitishe akaunti inapobidi.",
          "Create tutor accounts and suspend an account when needed.",
        )}
      >
        <NewUser onCreated={refresh} />
      </PageHeader>
      <div className="relative max-w-md pb-4">
        <Search className="absolute top-3.5 left-3.5 size-4 text-muted-foreground" />
        <label htmlFor="user-search" className="sr-only">
          {tr("Tafuta mtumiaji", "Search for a user")}
        </label>
        <Input
          id="user-search"
          className="h-11 pl-10"
          placeholder={tr("Tafuta kwa jina au barua pepe", "Search by name or email")}
          value={term}
          onChange={(e) => setTerm(e.target.value)}
        />
      </div>
      {users.isPending ? (
        <Skeleton className="h-64 w-full" />
      ) : users.isError ? (
        <ErrorState error={users.error} retry={() => users.refetch()} />
      ) : users.data.items.length === 0 ? (
        <Empty
          title={tr("Hakuna mtumiaji anayelingana", "No matching user")}
          hint={tr("Jaribu jina au barua pepe nyingine.", "Try another name or email.")}
        />
      ) : (
        <>
          <div className="overflow-x-auto rounded-2xl border bg-white">
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>{tr("Jina", "Name")}</TableHead>
                  <TableHead>{tr("Aina", "Type")}</TableHead>
                  <TableHead>{tr("Alijiunga", "Joined")}</TableHead>
                  <TableHead className="text-right">{tr("Akaunti inatumika", "Account active")}</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {users.data.items.map((u) => (
                  <TableRow key={u.id} className={u.active ? "" : "opacity-60"}>
                    <TableCell>
                      <span className="block font-medium">{u.name}</span>
                      <span className="block text-sm text-muted-foreground">{u.email}</span>
                    </TableCell>
                    <TableCell>{ROLE[u.role]}</TableCell>
                    <TableCell>{date(u.created_at)}</TableCell>
                    <TableCell className="text-right">
                      <Switch
                        checked={u.active}
                        disabled={u.id === me?.id}
                        onCheckedChange={(v) => (v ? setActive(u, true) : setToSuspend(u))}
                        aria-label={tr(`Akaunti ya ${u.name} inatumika`, `${u.name}'s account is active`)}
                      />
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>
          <div className="flex items-center justify-between pt-4 text-sm text-muted-foreground">
            <span>{tr(`Watumiaji ${users.data.total}`, users.data.total === 1 ? "1 user" : `${users.data.total} users`)}</span>
            {pages > 1 && (
              <span className="flex items-center gap-2">
                <Button variant="outline" size="lg" disabled={page <= 1} onClick={() => setPage(page - 1)}>
                  {tr("Iliyotangulia", "Previous")}
                </Button>
                {page} / {pages}
                <Button variant="outline" size="lg" disabled={page >= pages} onClick={() => setPage(page + 1)}>
                  {tr("Inayofuata", "Next")}
                </Button>
              </span>
            )}
          </div>
        </>
      )}
      <Dialog open={!!toSuspend} onOpenChange={(o) => !o && setToSuspend(null)}>
        <DialogContent className="sm:max-w-md">
          <DialogHeader>
            <DialogTitle className="font-heading text-xl text-usiku">
              {tr(`Sitisha akaunti ya ${toSuspend?.name ?? ""}?`, `Suspend ${toSuspend?.name ?? ""}'s account?`)}
            </DialogTitle>
            <DialogDescription>
              {tr(
                "Hataweza kuingia hadi uirejeshe. Kozi, alama na kazi zake zinabaki salama.",
                "They will not be able to log in until you restore it. Their courses, grades and work are kept.",
              )}
            </DialogDescription>
          </DialogHeader>
          <DialogFooter>
            <Button variant="ghost" className="h-10 px-4" onClick={() => setToSuspend(null)}>
              {tr("Ghairi", "Cancel")}
            </Button>
            <Button
              variant="destructive"
              className="h-10 px-4"
              loading={suspending}
              onClick={async () => {
                if (!toSuspend) return;
                setSuspending(true);
                await setActive(toSuspend, false);
                setSuspending(false);
                setToSuspend(null);
              }}
            >
              {tr("Sitisha akaunti", "Suspend account")}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </Page>
  );
}

export default function UsersPage() {
  return (
    <Protected roles={["super_admin"]}>
      <Users />
    </Protected>
  );
}
