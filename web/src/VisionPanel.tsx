import { useEffect, useState } from "react";
import { Camera, Search, Scan, Undo2, Square, Trash2 } from "lucide-react";
import "./vision.css";

type Pair = [number, number];
type Frame = {
  data_url: string;
  width: number;
  height: number;
  fps: number;
  source: string;
  session: string;
  frame_id: number;
  mode: string;
};
type Result = {
  frame: Frame;
  age_ms: number;
  max_age_ms: number;
  test: boolean;
  status: string;
  processing_ms: number;
  calibrated: boolean;
  errors_mm: number[];
  objects: {
    label: string;
    confidence: number;
    box: number[];
    center: Pair;
    estimate_mm?: Pair;
  }[];
};
type Props = {
  api: <T>(path: string, init?: RequestInit) => Promise<T>;
  search: string;
  setSearch: (s: string) => void;
};
const statuses: Record<string, string> = {
  preview: "Обзор",
  found: "Найдено",
  missing: "Объект не найден",
  multiple: "Несколько объектов · цель не выбрана",
  uncertain: "Цель не подтверждена",
  mock: "Тестовая камера · поиск недоступен",
};
const names: Record<string, string> = {
  cup: "Чашка",
  bottle: "Бутылка",
  apple: "Яблоко",
};
const corners = [
  "Начало (0, 0)",
  "Угол по X",
  "Противоположный угол",
  "Угол по Y",
  "Независимая точка",
];
const percent = (x: number, n: number) => (100 * x) / n + "%";

export default function VisionPanel({ api, search, setSearch }: Props) {
  const [command, setCommand] = useState(search || "Найди чашку");
  const [result, setResult] = useState<Result | null>(null);
  const [error, setError] = useState("");
  const [age, setAge] = useState(0);
  const [frozen, setFrozen] = useState<Frame | null>(null);
  const [points, setPoints] = useState<Pair[]>([]);
  const [dims, setDims] = useState(["", "", "", ""]);
  const [notice, setNotice] = useState("");
  useEffect(() => {
    if (frozen) return;
    if (search) setCommand(search);
    const cancel = new AbortController();
    let next: number,
      received = 0,
      ttl = 0;
    setResult(null);
    const tick = window.setInterval(() => {
      const elapsed = performance.now() - received;
      setAge(Math.round(elapsed));
      if (elapsed >= ttl) setResult(null);
    }, 100);
    async function update() {
      const start = performance.now();
      try {
        const response = search
          ? (
              await api<{ vision: Result }>("/ai/command", {
                method: "POST",
                body: JSON.stringify({ command: search }),
                signal: cancel.signal,
              })
            ).vision
          : await api<Result>("/vision/frame", { signal: cancel.signal });
        if (cancel.signal.aborted) return;
        received = start - response.age_ms;
        ttl = response.max_age_ms;
        if (performance.now() - received >= ttl) throw Error("Кадр устарел");
        setAge(Math.round(performance.now() - received));
        setResult(response);
        setError("");
      } catch (e) {
        if (cancel.signal.aborted) return;
        setResult(null);
        setError(String(e));
      }
      next = window.setTimeout(update, 350);
    }
    update();
    return () => {
      cancel.abort();
      clearTimeout(next);
      clearInterval(tick);
    };
  }, [search, frozen, api]);

  async function save() {
    if (!frozen) return;
    const [w, h, x, y] = dims.map(Number);
    const { session, width, height, source } = frozen;
    try {
      const t = await api<{ valid: boolean; errors_mm: number[] }>(
        "/vision/table",
        {
          method: "POST",
          body: JSON.stringify({
            session,
            source,
            width,
            height,
            pixels: points.slice(0, 4),
            mm: [
              [0, 0],
              [w, 0],
              [w, h],
              [0, h],
            ],
            check_pixels: [points[4]],
            check_mm: [[x, y]],
          }),
        },
      );
      setNotice(
        (t.valid ? "Калибровка принята" : "Перепроверь точки") +
          " · ошибка " +
          t.errors_mm[0] +
          " мм",
      );
      setFrozen(null);
    } catch (e) {
      setNotice(String(e));
    }
  }
  const f = frozen || result?.frame;
  return (
    <section id="vision" className="panel vision">
      <div className="panel-title">
        <Camera size={19} />
        <h2>Камера</h2>
        {f && (
          <strong>
            {["mock", "sample"].includes(f.mode) ? "ТЕСТ · " : ""}
            {f.mode}
          </strong>
        )}
      </div>
      {!frozen && (
        <form
          onSubmit={(e) => {
            e.preventDefault();
            if (
              /^найди\s+(чашку|бутылку|яблоко)[.!?]?$/iu.test(command.trim())
            ) {
              setNotice("");
              setSearch(command.trim());
            } else setNotice("Доступны чашка, бутылка и яблоко");
          }}
        >
          <input
            aria-label="Поиск на столе"
            value={command}
            onChange={(e) => setCommand(e.target.value)}
          />
          <button title="Найти">
            <Search size={18} />
          </button>
          {search && (
            <button
              type="button"
              title="Остановить поиск"
              onClick={() => setSearch("")}
            >
              <Square size={16} />
            </button>
          )}
        </form>
      )}
      {f ? (
        <div
          className="viewfinder"
          onClick={(e) => {
            if (!frozen || points.length >= 5) return;
            const r = e.currentTarget.getBoundingClientRect();
            setPoints([
              ...points,
              [
                ((e.clientX - r.left) * f.width) / r.width,
                ((e.clientY - r.top) * f.height) / r.height,
              ],
            ]);
          }}
        >
          <img
            draggable={false}
            src={f.data_url}
            alt="Рабочая зона"
            width={f.width}
            height={f.height}
          />
          {!frozen &&
            result?.objects.map(({ box: [x, y, w, h] }, i) => (
              <span
                key={i}
                style={{
                  left: percent(x, f.width),
                  top: percent(y, f.height),
                  width: percent(w, f.width),
                  height: percent(h, f.height),
                }}
              >
                <b>{i + 1}</b>
              </span>
            ))}
          {frozen &&
            points.map(([x, y], i) => (
              <b
                key={i}
                style={{ left: percent(x, f.width), top: percent(y, f.height) }}
              >
                {i + 1}
              </b>
            ))}
        </div>
      ) : (
        <div className="empty">{error || "Ожидание кадра"}</div>
      )}
      {frozen ? (
        <>
          <strong>Разметка · {corners[points.length] || "5 из 5"}</strong>
          <div className="measure">
            {["Ширина X", "Глубина Y", "Проверка X", "Проверка Y"].map(
              (label, i) => (
                <label key={label}>
                  {label}, мм
                  <input
                    type="number"
                    min="0"
                    value={dims[i]}
                    onChange={(e) =>
                      setDims(
                        dims.map((s, j) => (i === j ? e.target.value : s)),
                      )
                    }
                  />
                </label>
              ),
            )}
          </div>
          <footer>
            <button
              title="Отменить точку"
              onClick={() => setPoints(points.slice(0, -1))}
            >
              <Undo2 size={16} />
            </button>
            <button onClick={() => setFrozen(null)}>Отмена</button>
            <button
              disabled={points.length !== 5 || dims.some((d) => !d || +d < 0)}
              onClick={save}
            >
              Проверить
            </button>
          </footer>
        </>
      ) : (
        result &&
        f && (
          <>
            <small>
              {f.mode === "usb"
                ? f.source.split(":").slice(0, -2).join(":")
                : f.mode}{" "}
              · {f.width} × {f.height} · {f.fps} FPS · возраст ≤ {age} мс ·
              анализ {result.processing_ms} мс
            </small>
            <strong>{statuses[result.status]}</strong>
            {result.objects.map((item, i) => (
              <div key={i}>
                {i + 1}. {names[item.label]} ·{" "}
                {Math.round(item.confidence * 100)}% · центр{" "}
                {item.center.join(", ")} px
                {item.estimate_mm && (
                  <div>
                    Проекция на стол ≈ X {item.estimate_mm[0]}, Y{" "}
                    {item.estimate_mm[1]} мм
                  </div>
                )}
              </div>
            ))}
            <small>
              {result.calibrated
                ? "Стол · ошибка " + result.errors_mm.join(", ") + " мм"
                : "Стол не проверен"}
            </small>
            {["usb", "sample"].includes(f.mode) && (
              <footer>
                <button
                  onClick={() => {
                    setFrozen(f);
                    setPoints([]);
                    setNotice("");
                  }}
                >
                  <Scan size={16} />
                  Разметить стол
                </button>
                <button
                  title="Камера сдвинута · сбросить калибровку"
                  onClick={async () => {
                    setSearch("");
                    setResult(null);
                    try {
                      await api("/vision/table", { method: "DELETE" });
                      setNotice("Разметка удалена");
                    } catch (e) {
                      setNotice(String(e));
                    }
                  }}
                >
                  <Trash2 size={16} />
                </button>
              </footer>
            )}
          </>
        )
      )}
      {notice && <small role="status">{notice}</small>}
    </section>
  );
}
