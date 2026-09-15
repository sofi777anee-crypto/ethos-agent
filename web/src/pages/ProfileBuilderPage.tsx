import { useState } from "react";
import { useNavigate } from "react-router";
import { H2 } from "@nous-research/ui/ui/components/typography/h2";
import { Card, CardContent } from "@nous-research/ui/ui/components/card";
import { Button } from "@nous-research/ui/ui/components/button";
import { Input } from "@nous-research/ui/ui/components/input";
import { Label } from "@nous-research/ui/ui/components/label";
import { api } from "@/lib/api";
import { useProfileScope } from "@/contexts/useProfileScope";

const PROFILE_NAME_RE = /^[a-z0-9][a-z0-9_-]{0,63}$/;

export default function ProfileBuilderPage() {
  const navigate = useNavigate();
  const { setProfile } = useProfileScope();
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [creating, setCreating] = useState(false);
  const nameValid = PROFILE_NAME_RE.test(name.trim());

  const handleCreate = async () => {
    const normalizedName = name.trim().toLowerCase();
    if (!PROFILE_NAME_RE.test(normalizedName)) return;
    setCreating(true);
    try {
      await api.createProfile({
        name: normalizedName,
        clone_from: null,
        description: description.trim() || undefined,
      });
      setProfile(normalizedName);
      navigate("/chat-bubbles?new=1");
    } catch (error) {
      console.error("Create profile failed", error);
    } finally {
      setCreating(false);
    }
  };

  return (
    <div className="mx-auto w-full max-w-3xl space-y-6 p-4">
      <div className="flex items-center justify-between">
        <H2>New profile</H2>
        <Button ghost onClick={() => navigate("/profiles")}>Cancel</Button>
      </div>

      <Card>
        <CardContent className="space-y-5 p-5">
          <div className="space-y-1.5">
            <Label htmlFor="pb-name">Profile name</Label>
            <Input
              id="pb-name"
              placeholder="study-mentor"
              value={name}
              onChange={(event) => setName(event.target.value)}
              onKeyDown={(event) => {
                if (event.key === "Enter" && nameValid && !creating) void handleCreate();
              }}
              autoFocus
            />
            {name && !nameValid && (
              <p className="text-xs text-destructive">
                Use lowercase letters, digits, hyphens, and underscores; start with a letter or digit.
              </p>
            )}
          </div>

          <div className="space-y-1.5">
            <Label htmlFor="pb-desc">Instructions / description (optional)</Label>
            <textarea
              id="pb-desc"
              className="min-h-36 w-full border border-border bg-background/30 px-3 py-2 text-sm outline-none focus:ring-2 focus:ring-primary"
              placeholder="مثال: أنت مدرس رياضيات. اشرح بالعربية وبخطوات واضحة، وابدأ كل رد بخلاصة قصيرة."
              value={description}
              onChange={(event) => setDescription(event.target.value)}
            />
            <p className="text-xs text-muted-foreground">
              سيستخدم الوكيل هذا النص كتعليمات Profile فعلية أثناء المحادثة.
            </p>
          </div>

          <div className="flex justify-end gap-2">
            <Button ghost onClick={() => navigate("/profiles")}>Cancel</Button>
            <Button onClick={() => void handleCreate()} disabled={!nameValid || creating}>
              {creating ? "Creating…" : "Create profile"}
            </Button>
          </div>
        </CardContent>
      </Card>
    </div>
  );
}

export { PROFILE_NAME_RE };
