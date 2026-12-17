"use client";

import React, { useCallback, useEffect, useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Bold,
  BookOpen,
  CheckCircle2,
  Code2,
  Heading2,
  Italic,
  List,
  Pencil,
  Plus,
  Save,
  X,
} from "lucide-react";
import { apiFetch, ApiError } from "@/lib/api-client";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";

interface KnowledgeBaseResponse {
  content: string;
}

interface KnowledgeBaseEditorProps {
  canRead: boolean;
  canWrite: boolean;
}

function escapeHtml(raw: string): string {
  return raw
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function inlineMdToHtml(raw: string): string {
  const escaped = escapeHtml(raw);
  return escaped
    .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
    .replace(/(^|[^*])\*([^*]+)\*/g, "$1<em>$2</em>")
    .replace(/`([^`]+)`/g, "<code>$1</code>");
}

/** Convert studio Markdown into clean semantic HTML for the rich in-place editor. */
export function markdownToHtml(markdown: string): string {
  const lines = markdown.split(/\r?\n/);
  const out: string[] = [];
  let inList = false;

  const closeList = () => {
    if (inList) {
      out.push("</ul>");
      inList = false;
    }
  };

  for (const rawLine of lines) {
    const trimmed = rawLine.trim();
    if (!trimmed) {
      closeList();
      continue;
    }

    if (trimmed.startsWith("### ")) {
      closeList();
      out.push(`<h3>${inlineMdToHtml(trimmed.slice(4).trim())}</h3>`);
    } else if (trimmed.startsWith("## ")) {
      closeList();
      out.push(`<h2>${inlineMdToHtml(trimmed.slice(3).trim())}</h2>`);
    } else if (trimmed.startsWith("# ")) {
      closeList();
      out.push(`<h1>${inlineMdToHtml(trimmed.slice(2).trim())}</h1>`);
    } else if (trimmed.startsWith("- ") || trimmed.startsWith("* ")) {
      if (!inList) {
        out.push("<ul>");
        inList = true;
      }
      const indent = rawLine.search(/\S|$/);
      const cls = indent >= 2 ? ' data-nested="true"' : "";
      out.push(`<li${cls}>${inlineMdToHtml(trimmed.slice(2).trim())}</li>`);
    } else {
      closeList();
      out.push(`<p>${inlineMdToHtml(trimmed)}</p>`);
    }
  }
  closeList();
  return out.join("");
}

function nodeChildrenToInlineMd(node: Node): string {
  if (node.nodeType === Node.TEXT_NODE) {
    return (node.textContent || "").replace(/\u00a0/g, " ");
  }
  if (node.nodeType !== Node.ELEMENT_NODE) return "";

  const el = node as HTMLElement;
  const tag = el.tagName.toUpperCase();
  if (tag === "BR") return "\n";

  const inner = Array.from(el.childNodes).map(nodeChildrenToInlineMd).join("");
  if (!inner) return "";

  if (tag === "STRONG" || tag === "B") return `**${inner}**`;
  if (tag === "EM" || tag === "I") return `*${inner}*`;
  if (tag === "CODE") return `\`${inner}\``;
  return inner;
}

/** Serialize edited rich DOM back to clean Markdown while preserving headings, bullets, and emphasis. */
export function htmlElementToMarkdown(root: HTMLElement): string {
  const blocks: string[] = [];

  const visitBlock = (el: HTMLElement) => {
    const tag = el.tagName.toUpperCase();
    if (tag === "H1") {
      const txt = nodeChildrenToInlineMd(el).trim();
      if (txt) blocks.push(`# ${txt}`, "");
    } else if (tag === "H2") {
      const txt = nodeChildrenToInlineMd(el).trim();
      if (txt) blocks.push(`## ${txt}`);
    } else if (tag === "H3") {
      const txt = nodeChildrenToInlineMd(el).trim();
      if (txt) blocks.push(`### ${txt}`);
    } else if (tag === "UL" || tag === "OL") {
      Array.from(el.children).forEach((child) => {
        if (child.tagName.toUpperCase() === "LI") {
          const li = child as HTMLElement;
          const prefix = li.dataset.nested === "true" ? "  - " : "- ";
          const txt = nodeChildrenToInlineMd(li).trim();
          if (txt) blocks.push(`${prefix}${txt}`);
        }
      });
      blocks.push("");
    } else if (tag === "P" || tag === "DIV") {
      const txt = nodeChildrenToInlineMd(el).trim();
      if (txt) blocks.push(txt, "");
    }
  };

  Array.from(root.childNodes).forEach((child) => {
    if (child.nodeType === Node.TEXT_NODE) {
      const txt = (child.textContent || "").trim();
      if (txt) blocks.push(txt, "");
    } else if (child.nodeType === Node.ELEMENT_NODE) {
      visitBlock(child as HTMLElement);
    }
  });

  return blocks
    .join("\n")
    .replace(/\n{3,}/g, "\n\n")
    .trim();
}

export function KnowledgeBaseEditor({ canRead, canWrite }: KnowledgeBaseEditorProps) {
  const queryClient = useQueryClient();
  const editorRef = useRef<HTMLDivElement | null>(null);

  const [savedContent, setSavedContent] = useState("");
  const [liveMarkdown, setLiveMarkdown] = useState("");
  const [isEditing, setIsEditing] = useState(false);
  const [rawMode, setRawMode] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const { data, isLoading } = useQuery({
    queryKey: ["ai", "knowledge-base"],
    queryFn: () => apiFetch<KnowledgeBaseResponse>("/ai/knowledge-base"),
    enabled: canRead,
  });

  const syncEditorDom = useCallback((markdown: string) => {
    if (!editorRef.current) return;
    editorRef.current.innerHTML = markdownToHtml(markdown);
  }, []);

  useEffect(() => {
    if (data && !isEditing) {
      setSavedContent(data.content);
      setLiveMarkdown(data.content);
      syncEditorDom(data.content);
    }
  }, [data, isEditing, syncEditorDom]);

  useEffect(() => {
    if (!rawMode) {
      syncEditorDom(liveMarkdown);
    }
  }, [rawMode, syncEditorDom, isEditing]); // eslint-disable-line react-hooks/exhaustive-deps

  const saveMutation = useMutation({
    mutationFn: (content: string) =>
      apiFetch<KnowledgeBaseResponse>("/ai/knowledge-base", {
        method: "PUT",
        body: JSON.stringify({ content }),
      }),
    onSuccess: (res) => {
      setSavedContent(res.content);
      setLiveMarkdown(res.content);
      setIsEditing(false);
      setRawMode(false);
      setErrorMsg(null);
      setNotice("Knowledge base saved — applies automatically on the next Gemini Live call.");
      queryClient.setQueryData(["ai", "knowledge-base"], res);
      window.setTimeout(() => syncEditorDom(res.content), 0);
    },
    onError: (err) => {
      setNotice(null);
      setErrorMsg(err instanceof ApiError ? err.message : "Failed to save knowledge base.");
    },
  });

  const handleRichInput = () => {
    if (!editorRef.current) return;
    setLiveMarkdown(htmlElementToMarkdown(editorRef.current));
  };

  const enterEdit = () => {
    if (!canWrite) return;
    setNotice(null);
    setErrorMsg(null);
    setIsEditing(true);
    window.setTimeout(() => editorRef.current?.focus(), 20);
  };

  const cancelEdit = () => {
    setLiveMarkdown(savedContent);
    setIsEditing(false);
    setRawMode(false);
    setErrorMsg(null);
    window.setTimeout(() => syncEditorDom(savedContent), 0);
  };

  const runFormat = (command: string, value?: string) => {
    if (!editorRef.current) return;
    editorRef.current.focus();
    document.execCommand(command, false, value);
    handleRichInput();
  };

  const insertNewSection = () => {
    if (rawMode) {
      setLiveMarkdown((prev) => `${prev.trimEnd()}\n\n## New Section\n- **Topic:** Add details here`);
      return;
    }
    if (!editorRef.current) return;
    editorRef.current.focus();
    const h2 = document.createElement("h2");
    h2.textContent = "New Section";
    const ul = document.createElement("ul");
    const li = document.createElement("li");
    li.innerHTML = "<strong>Topic:</strong> Add details here";
    ul.appendChild(li);
    editorRef.current.appendChild(h2);
    editorRef.current.appendChild(ul);
    handleRichInput();
    li.scrollIntoView({ behavior: "smooth", block: "nearest" });
  };

  const handleSave = () => {
    const md =
      !rawMode && editorRef.current ? htmlElementToMarkdown(editorRef.current) : liveMarkdown;
    saveMutation.mutate(md);
  };

  if (!canRead) return null;

  const isDirty = liveMarkdown.trim() !== savedContent.trim();

  return (
    <Card className="overflow-hidden border-slate-200 shadow-sm">
      <CardHeader className="flex flex-col gap-3 border-b border-slate-100 bg-slate-50/80 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <CardTitle className="flex items-center gap-2 text-base">
            <BookOpen className="h-4 w-4 text-blue-600" />
            Gemini Live Studio Knowledge Base
          </CardTitle>
          <CardDescription>
            Click directly inside the document to edit studio locations, timings, programs, and FAQs live.
          </CardDescription>
        </div>

        {canWrite && (
          <div className="flex flex-wrap items-center gap-2">
            {!isEditing ? (
              <Button type="button" size="sm" variant="outline" onClick={enterEdit}>
                <Pencil className="mr-1.5 h-3.5 w-3.5" />
                Edit In-Place
              </Button>
            ) : (
              <>
                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  onClick={() => setRawMode((r) => !r)}
                >
                  <Code2 className="mr-1.5 h-3.5 w-3.5" />
                  {rawMode ? "Rich Editor" : "Markdown"}
                </Button>
                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  disabled={saveMutation.isPending}
                  onClick={cancelEdit}
                >
                  <X className="mr-1.5 h-3.5 w-3.5" />
                  Cancel
                </Button>
                <Button
                  type="button"
                  size="sm"
                  disabled={!liveMarkdown.trim() || !isDirty || saveMutation.isPending}
                  onClick={handleSave}
                >
                  <Save className="mr-1.5 h-3.5 w-3.5" />
                  {saveMutation.isPending ? "Saving..." : "Save Changes"}
                </Button>
              </>
            )}
          </div>
        )}
      </CardHeader>

      <CardContent className="space-y-3 pt-4">
        {notice && (
          <div className="flex items-center gap-2 rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-2 text-xs font-medium text-emerald-800">
            <CheckCircle2 className="h-4 w-4 shrink-0" />
            <span>{notice}</span>
          </div>
        )}
        {errorMsg && (
          <div className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs font-medium text-red-700">
            {errorMsg}
          </div>
        )}

        <div
          className={`overflow-hidden rounded-2xl border transition ${
            isEditing
              ? "border-blue-400 bg-white shadow-sm ring-4 ring-blue-50"
              : "border-slate-200 bg-white hover:border-blue-200"
          }`}
        >
          {/* Rich In-Place Toolbar (only shown when editing) */}
          {isEditing && !rawMode && (
            <div className="flex flex-wrap items-center gap-1.5 border-b border-slate-100 bg-slate-50/90 px-4 py-2">
              <button
                type="button"
                onMouseDown={(e) => {
                  e.preventDefault();
                  runFormat("bold");
                }}
                className="inline-flex h-7 w-7 items-center justify-center rounded-md border border-slate-200 bg-white text-slate-700 hover:border-blue-300 hover:text-blue-700"
                title="Bold"
              >
                <Bold className="h-3.5 w-3.5" />
              </button>
              <button
                type="button"
                onMouseDown={(e) => {
                  e.preventDefault();
                  runFormat("italic");
                }}
                className="inline-flex h-7 w-7 items-center justify-center rounded-md border border-slate-200 bg-white text-slate-700 hover:border-blue-300 hover:text-blue-700"
                title="Italic"
              >
                <Italic className="h-3.5 w-3.5" />
              </button>
              <button
                type="button"
                onMouseDown={(e) => {
                  e.preventDefault();
                  runFormat("formatBlock", "H2");
                }}
                className="inline-flex h-7 items-center gap-1 rounded-md border border-slate-200 bg-white px-2 text-xs font-semibold text-slate-700 hover:border-blue-300 hover:text-blue-700"
                title="Section Heading"
              >
                <Heading2 className="h-3.5 w-3.5" />
                Heading
              </button>
              <button
                type="button"
                onMouseDown={(e) => {
                  e.preventDefault();
                  runFormat("insertUnorderedList");
                }}
                className="inline-flex h-7 items-center gap-1 rounded-md border border-slate-200 bg-white px-2 text-xs font-semibold text-slate-700 hover:border-blue-300 hover:text-blue-700"
                title="Bullet List"
              >
                <List className="h-3.5 w-3.5" />
                Bullet
              </button>
              <button
                type="button"
                onMouseDown={(e) => {
                  e.preventDefault();
                  insertNewSection();
                }}
                className="ml-auto inline-flex h-7 items-center gap-1 rounded-md border border-blue-200 bg-blue-50 px-2.5 text-xs font-semibold text-blue-700 hover:bg-blue-100"
              >
                <Plus className="h-3.5 w-3.5" />
                Add Section
              </button>
            </div>
          )}

          {isLoading ? (
            <div className="flex min-h-[540px] items-center justify-center text-xs text-slate-400">
              Loading studio knowledge base...
            </div>
          ) : rawMode && isEditing ? (
            <textarea
              value={liveMarkdown}
              onChange={(e) => setLiveMarkdown(e.target.value)}
              spellCheck={false}
              rows={28}
              className="min-h-[580px] w-full resize-y bg-slate-50/40 p-6 font-mono text-xs leading-relaxed text-slate-800 outline-none"
            />
          ) : (
            <div
              ref={editorRef}
              contentEditable={canWrite && isEditing}
              suppressContentEditableWarning
              onClick={() => {
                if (canWrite && !isEditing) enterEdit();
              }}
              onInput={handleRichInput}
              className={`kb-rich-doc min-h-[560px] w-full p-6 sm:p-8 outline-none ${
                canWrite && !isEditing ? "cursor-text" : ""
              } [&>h1]:mb-2 [&>h1]:text-xl [&>h1]:font-extrabold [&>h1]:tracking-tight [&>h1]:text-slate-900 [&>h2]:mt-6 [&>h2]:mb-2.5 [&>h2]:border-b [&>h2]:border-slate-100 [&>h2]:pb-1.5 [&>h2]:text-base [&>h2]:font-bold [&>h2]:text-blue-700 [&>h3]:mt-4 [&>h3]:mb-1.5 [&>h3]:text-sm [&>h3]:font-bold [&>h3]:text-slate-800 [&>p]:mb-3 [&>p]:text-sm [&>p]:leading-relaxed [&>p]:text-slate-600 [&>ul]:mb-4 [&>ul]:space-y-2 [&>ul]:pl-5 [&>ul]:list-disc [&>ul>li]:text-sm [&>ul>li]:leading-relaxed [&>ul>li]:text-slate-700 [&>ul>li[data-nested='true']]:ml-5 [&>ul>li>strong]:font-semibold [&>ul>li>strong]:text-slate-900 [&_code]:rounded-md [&_code]:border [&_code]:border-blue-200 [&_code]:bg-blue-50 [&_code]:px-1.5 [&_code]:py-0.5 [&_code]:font-mono [&_code]:text-xs [&_code]:text-blue-800`}
            />
          )}
        </div>

        <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-slate-500">
          <span>
            {canWrite
              ? isEditing
                ? isDirty
                  ? "Editing in-place — click Save Changes to push live to the next Gemini Live call."
                  : "Editing in-place — start typing anywhere in the document."
                : "Click anywhere inside the Knowledge Base document above to edit in-place."
              : "Read-only document view (Head Office / Studio Manager role required to edit)."}
          </span>
          <span className="font-mono">{liveMarkdown.length} chars</span>
        </div>
      </CardContent>
    </Card>
  );
}
