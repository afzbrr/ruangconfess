import {useState} from 'react';
import {Check, Copy, Database, FileCode2, MessageSquareHeart, ShieldAlert} from 'lucide-react';
import mainPyCode from '../main.py?raw';
import filterPyCode from '../filter.py?raw';
import requirementsCode from '../requirements.txt?raw';
import readmeCode from '../README.md?raw';

type FileTabKey = 'main.py' | 'filter.py' | 'requirements.txt' | 'README.md';

interface ProjectFile {
  key: FileTabKey;
  subtitle: string;
  content: string;
}

const PROJECT_FILES: ProjectFile[] = [
  {
    key: 'main.py',
    subtitle: 'Bot (python-telegram-bot) + Userbot (Pyrogram) + SQLite dalam 1 loop asyncio',
    content: mainPyCode,
  },
  {
    key: 'filter.py',
    subtitle: 'Daftar kata kasar, jorok, penghinaan Bahasa Indonesia & deteksi bypass',
    content: filterPyCode,
  },
  {
    key: 'requirements.txt',
    subtitle: 'Dependensi Python untuk Koyeb, Railway, Replit, maupun lokal',
    content: requirementsCode,
  },
  {
    key: 'README.md',
    subtitle: 'Panduan lengkap setup Session String dan deploy dari GitHub',
    content: readmeCode,
  },
];

const FLOW_STEPS = [
  {
    step: '01',
    title: 'Pengirim kirim /start & /confess',
    detail: 'Bot memandu step-by-step: nama pengirim, @username penerima, dan isi pesan confess.',
  },
  {
    step: '02',
    title: 'Filter Bahasa Indonesia di setiap input',
    detail: 'Setiap input dicek lewat filter.py. Jika ada kata kasar/jorok/menyakiti hati, input ditolak dan diminta kirim ulang.',
  },
  {
    step: '03',
    title: 'Konfirmasi & /done ke Pyrogram Userbot',
    detail: 'Userbot langsung mengirim DM dari akun Telegram asli ke @username penerima dan menyimpan mapping ke confess.db.',
  },
  {
    step: '04',
    title: 'Balas-balasan dua arah otomatis',
    detail: 'Balasan penerima di Userbot diteruskan Bot ke pengirim; balasan pengirim di Bot diteruskan Userbot ke penerima.',
  },
];

export default function App() {
  const [activeKey, setActiveKey] = useState<FileTabKey>('main.py');
  const [copiedKey, setCopiedKey] = useState<FileTabKey | null>(null);

  const activeFile = PROJECT_FILES.find((file) => file.key === activeKey) ?? PROJECT_FILES[0];

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(activeFile.content);
      setCopiedKey(activeFile.key);
      window.setTimeout(() => setCopiedKey(null), 1800);
    } catch {
      // Clipboard API tidak tersedia di beberapa konteks iframe
    }
  };

  return (
    <div className="min-h-screen bg-zinc-950 text-zinc-100 antialiased">
      <header className="border-b border-zinc-800 bg-zinc-950/90">
        <div className="mx-auto flex max-w-6xl flex-col gap-3 px-6 py-6 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <div className="flex items-center gap-2.5">
              <MessageSquareHeart className="h-5 w-5 text-rose-400" />
              <h1 className="text-xl font-semibold tracking-tight text-white">RUANG CONFESS</h1>
            </div>
            <p className="mt-1 text-sm text-zinc-400">
              Bot Confess Telegram (python-telegram-bot + Pyrogram Userbot + SQLite lokal) siap deploy di Koyeb, Railway, atau Replit.
            </p>
          </div>
          <div className="flex flex-wrap gap-4 text-xs text-zinc-400">
            <span className="inline-flex items-center gap-1.5">
              <ShieldAlert className="h-4 w-4 text-amber-400" />
              Filter Bahasa Indonesia
            </span>
            <span className="inline-flex items-center gap-1.5">
              <Database className="h-4 w-4 text-emerald-400" />
              SQLite confess.db
            </span>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-6xl space-y-8 px-6 py-8">
        <section aria-label="Alur Sistem" className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {FLOW_STEPS.map((item) => (
            <div
              key={item.step}
              className="rounded-xl border border-zinc-800 bg-zinc-900/60 p-4"
            >
              <div className="font-mono text-xs font-semibold text-rose-400">{item.step}</div>
              <h2 className="mt-1.5 text-sm font-medium text-zinc-100">{item.title}</h2>
              <p className="mt-1.5 text-xs leading-relaxed text-zinc-400">{item.detail}</p>
            </div>
          ))}
        </section>

        <section
          aria-label="Berkas Proyek Python"
          className="overflow-hidden rounded-xl border border-zinc-800 bg-zinc-900/50"
        >
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-zinc-800 bg-zinc-900 px-4 py-3">
            <div className="flex flex-wrap items-center gap-1.5" role="tablist">
              {PROJECT_FILES.map((file) => {
                const isActive = file.key === activeFile.key;
                return (
                  <button
                    key={file.key}
                    type="button"
                    role="tab"
                    aria-selected={isActive}
                    onClick={() => setActiveKey(file.key)}
                    className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 font-mono text-xs transition-colors ${
                      isActive
                        ? 'bg-zinc-800 font-medium text-white'
                        : 'text-zinc-400 hover:bg-zinc-800/60 hover:text-zinc-200'
                    }`}
                  >
                    <FileCode2 className="h-3.5 w-3.5" />
                    {file.key}
                  </button>
                );
              })}
            </div>

            <button
              type="button"
              onClick={handleCopy}
              className="inline-flex items-center gap-1.5 rounded-lg border border-zinc-700 bg-zinc-800 px-3 py-1.5 text-xs font-medium text-zinc-200 transition-colors hover:border-zinc-600 hover:bg-zinc-700"
            >
              {copiedKey === activeFile.key ? (
                <>
                  <Check className="h-3.5 w-3.5 text-emerald-400" />
                  Tersalin
                </>
              ) : (
                <>
                  <Copy className="h-3.5 w-3.5" />
                  Salin {activeFile.key}
                </>
              )}
            </button>
          </div>

          <div className="border-b border-zinc-800/80 bg-zinc-950/60 px-4 py-2 text-xs text-zinc-400">
            {activeFile.subtitle}
          </div>

          <pre className="max-h-[620px] overflow-auto p-4 font-mono text-xs leading-relaxed text-zinc-200">
            <code>{activeFile.content}</code>
          </pre>
        </section>
      </main>
    </div>
  );
}
