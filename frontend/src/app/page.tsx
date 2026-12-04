import Link from "next/link";

const supportedScripts = [
  {
    name: "Shahmukhi",
    sample: "لوک ورثہ",
    dir: "rtl" as const,
    lang: "pa-Arab",
    note: "Right-to-left script support",
  },
  {
    name: "Gurmukhi",
    sample: "ਲੋਕ ਵਿਰਸਾ",
    dir: "ltr" as const,
    lang: "pa-Guru",
    note: "Left-to-right script support",
  },
  {
    name: "Roman Punjabi",
    sample: "LokVirsa",
    dir: "ltr" as const,
    lang: "pa-Latn",
    note: "Latin script support",
  },
];

export default function HomePage() {
  return (
    <section className="mx-auto max-w-5xl px-4 py-12 sm:px-6 sm:py-16">
      <div className="max-w-2xl space-y-6">
        <span className="inline-block rounded-md border border-black bg-brand px-3 py-1 text-xs font-semibold tracking-wide text-black uppercase">
          Digital Punjabi Ecosystem
        </span>

        <h1 className="text-3xl font-bold tracking-tight text-black sm:text-4xl">
          Learn Punjabi with clarity and joy.
        </h1>

        <p className="text-base leading-relaxed text-neutral-700 sm:text-lg">
          LokVirsa is starting with a simple, child-friendly learning platform featuring stories,
          cartoons, short lessons, and educational games across all three Punjabi scripts.
        </p>

        <div className="flex flex-wrap items-center gap-3 pt-2">
          <Link
            href="/learn"
            className="inline-flex min-h-11 items-center justify-center rounded-md border border-black bg-brand px-5 py-2.5 text-sm font-semibold text-black transition-colors hover:bg-[#93e60d] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-black"
          >
            Explore Kids Zone
          </Link>
          <Link
            href="#supported-scripts"
            className="inline-flex min-h-11 items-center justify-center rounded-md border border-neutral-300 bg-white px-5 py-2.5 text-sm font-semibold text-black hover:bg-neutral-100 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-black"
          >
            Supported Scripts
          </Link>
        </div>
      </div>

      <div id="supported-scripts" className="mt-14 border-t border-neutral-200 pt-10">
        <h2 className="text-xl font-bold text-black">Three Ways of Writing Punjabi</h2>
        <p className="mt-2 max-w-2xl text-sm text-neutral-700">
          The frontend foundation is structured to support right-to-left and left-to-right Punjabi
          scripts cleanly.
        </p>

        <div className="mt-6 grid gap-4 sm:grid-cols-3">
          {supportedScripts.map((script) => (
            <article
              key={script.name}
              className="rounded-lg border border-neutral-200 bg-neutral-100 p-5"
            >
              <p className="text-xs font-semibold tracking-wide text-neutral-600 uppercase">
                {script.name}
              </p>
              <p
                lang={script.lang}
                dir={script.dir}
                className="mt-3 text-2xl font-bold text-black"
              >
                {script.sample}
              </p>
              <p className="mt-2 text-xs text-neutral-600">{script.note}</p>
            </article>
          ))}
        </div>
      </div>
    </section>
  );
}
