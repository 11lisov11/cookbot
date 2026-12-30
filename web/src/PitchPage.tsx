import {
  ArrowRight,
  Bot,
  Calculator,
  Camera,
  Check,
  CheckCircle2,
  ChefHat,
  Clock3,
  CircleDollarSign,
  Code2,
  Cpu,
  Database,
  Hand,
  Home,
  Layers3,
  Menu,
  PackageCheck,
  Printer,
  Route,
  Server,
  ShieldCheck,
  Sparkles,
  Store,
  Target,
  Utensils,
  WifiOff,
  Wrench,
  X,
  Zap
} from "lucide-react";
import { useEffect, useState } from "react";

const productPrinciples = [
  {
    icon: WifiOff,
    title: "Работает локально",
    text: "Ручное управление, рецепты и safety-контур не зависят от облака."
  },
  {
    icon: ShieldCheck,
    title: "Безопасность выше AI",
    text: "Модель предлагает план, но разрешение на действие выдаёт детерминированный валидатор."
  },
  {
    icon: Layers3,
    title: "Модульная архитектура",
    text: "Камера, рука, захват, рабочие зоны и бытовые приборы подключаются поэтапно."
  }
];

const workflow = [
  {
    index: "01",
    icon: ChefHat,
    title: "Рецепт",
    text: "Человек выбирает блюдо, порции и доступные ингредиенты."
  },
  {
    index: "02",
    icon: Sparkles,
    title: "План",
    text: "AI переводит намерение в ограниченный JSON-план без прямого доступа к моторам."
  },
  {
    index: "03",
    icon: ShieldCheck,
    title: "Проверка",
    text: "Safety layer проверяет рабочую зону, состояние осей и разрешённые операции."
  },
  {
    index: "04",
    icon: Bot,
    title: "Исполнение",
    text: "Mega управляет движением, а камера и концевики подтверждают состояние станции."
  }
];

const audiences = [
  {
    icon: Store,
    label: "Первый рынок",
    title: "Meal-prep и центральные кухни",
    text: "Стандартизированный cold-prep поток, десятки повторов в смену и измеримый эффект на одной рабочей станции."
  },
  {
    icon: Hand,
    label: "Сильный сценарий",
    title: "Ассистивная готовка",
    text: "Помощь людям с ограниченной моторикой без передачи всей кухни автономной системе."
  },
  {
    icon: Home,
    label: "Долгосрочная цель",
    title: "Домашняя роботизированная кухня",
    text: "Персональные рецепты, локальная приватность и работа с привычной кухонной средой."
  }
];

const businessLines = [
  {
    icon: PackageCheck,
    title: "Станция",
    text: "Роборука, рабочая поверхность, камера, захват и безопасный контроллер."
  },
  {
    icon: Code2,
    title: "Программная платформа",
    text: "Управление, диагностика, библиотека проверенных рецептов и обновления."
  },
  {
    icon: CircleDollarSign,
    title: "Сервис",
    text: "Установка, калибровка, обучение оператора и техническое обслуживание."
  }
];

const roadmap = [
  {
    phase: "Сейчас",
    title: "Локальный MVP",
    text: "PWA, FastAPI, симулятор, safety gate, Mega firmware и автоматизированные проверки."
  },
  {
    phase: "Этап 1",
    title: "Контролируемая cold-prep ячейка",
    text: "Перекладывание, дозирование, захват, инспекция и три повторяемых демонстрационных сценария."
  },
  {
    phase: "Этап 2",
    title: "Пилот с кухней",
    text: "Один оператор, одна станция, измерение времени участия, успешных циклов и себестоимости порции."
  },
  {
    phase: "Этап 3",
    title: "Проверенные горячие процессы",
    text: "Интеграция сертифицированных приборов только после аппаратного ESTOP и валидации рисков."
  }
];

const currentProduct = [
  "Мобильная PWA для управления и диагностики",
  "Backend с REST, WebSocket и строгими схемами",
  "Симулятор и Fake Mega для разработки без железа",
  "Прошивка Mega с ESTOP, лимитами и профилями движения",
  "ADB-деплой на UNO Q и Bluetooth/RFCOMM-контур",
  "CI, 85 автотестов и воспроизводимый release bundle"
];

const defensibility = [
  {
    icon: Code2,
    title: "Библиотека действий",
    text: "Захват, перемещение, инспекция и дозирование становятся версионируемыми примитивами, а не кодом под одно блюдо."
  },
  {
    icon: Database,
    title: "Данные калибровки",
    text: "Каждая проверенная рабочая зона добавляет профили геометрии, инструментов, траекторий и допустимых отклонений."
  },
  {
    icon: ShieldCheck,
    title: "Safety evidence",
    text: "Preflight, события ESTOP, причины отказов и результаты циклов формируют доказуемую историю безопасного поведения."
  },
  {
    icon: ChefHat,
    title: "Надёжность рецептов",
    text: "Ценность растёт с числом повторяемых сценариев, прошедших одинаковые критерии качества на реальной станции."
  }
];

const pilotPartners = [
  {
    icon: Store,
    title: "Пилотная кухня",
    text: "Повторяемый cold-prep процесс, оператор и возможность измерять цикл в реальной смене."
  },
  {
    icon: Wrench,
    title: "Инженерный партнёр",
    text: "Оснастка рабочей зоны, аппаратный ESTOP, оценка рисков и подготовка воспроизводимой ячейки."
  },
  {
    icon: CircleDollarSign,
    title: "Партнёр развития",
    text: "Экспертиза в hardware-продукте, робототехнике или операционной экономике кухни."
  }
];

const rubles = new Intl.NumberFormat("ru-RU", { maximumFractionDigits: 0 });

export default function PitchPage() {
  const [menuOpen, setMenuOpen] = useState(false);
  const [cyclesPerDay, setCyclesPerDay] = useState(60);
  const [minutesSaved, setMinutesSaved] = useState(2.5);
  const [laborRate, setLaborRate] = useState(600);
  const [workDays, setWorkDays] = useState(26);

  const monthlyHours = (cyclesPerDay * minutesSaved * workDays) / 60;
  const monthlyLaborValue = monthlyHours * laborRate;
  const annualLaborValue = monthlyLaborValue * 12;

  useEffect(() => {
    const previousTitle = document.title;
    document.title = "CookBot | Роботизированная кухня";
    document.body.classList.add("pitch-body");
    document.documentElement.classList.add("pitch-root");

    const scrollFrame = window.requestAnimationFrame(() => {
      const targetId = window.location.hash.slice(1);
      if (targetId) {
        const target = document.getElementById(targetId);
        if (target) {
          const previousScrollBehavior = document.documentElement.style.scrollBehavior;
          document.documentElement.style.scrollBehavior = "auto";
          target.scrollIntoView();
          document.documentElement.style.scrollBehavior = previousScrollBehavior;
        }
      }
    });

    return () => {
      window.cancelAnimationFrame(scrollFrame);
      document.title = previousTitle;
      document.body.classList.remove("pitch-body");
      document.documentElement.classList.remove("pitch-root");
    };
  }, []);

  const closeMenu = () => setMenuOpen(false);
  const printPitch = () => window.print();

  const economicsInputs = [
    {
      id: "cycles-per-day",
      label: "Циклов в день",
      value: cyclesPerDay,
      min: 10,
      max: 200,
      step: 5,
      suffix: "",
      onChange: setCyclesPerDay
    },
    {
      id: "minutes-saved",
      label: "Экономия на цикле",
      value: minutesSaved,
      min: 0.5,
      max: 10,
      step: 0.5,
      suffix: "мин",
      onChange: setMinutesSaved
    },
    {
      id: "labor-rate",
      label: "Стоимость часа оператора",
      value: laborRate,
      min: 200,
      max: 2000,
      step: 50,
      suffix: "₽",
      onChange: setLaborRate
    },
    {
      id: "work-days",
      label: "Рабочих дней в месяц",
      value: workDays,
      min: 10,
      max: 31,
      step: 1,
      suffix: "дн.",
      onChange: setWorkDays
    }
  ];

  return (
    <div className="pitch-page">
      <a className="pitch-skip-link" href="#pitch-main">
        Перейти к содержанию
      </a>

      <header className="pitch-header">
        <div className="pitch-header-inner">
          <a className="pitch-brand" href="/pitch/" aria-label="CookBot, начало страницы">
            <span className="pitch-brand-mark" aria-hidden="true">
              <Bot size={22} />
            </span>
            <span>CookBot</span>
          </a>

          <nav className="pitch-nav" aria-label="Навигация по презентации">
            <a href="#idea">Идея</a>
            <a href="#product">Продукт</a>
            <a href="#market">Рынок</a>
            <a href="#economics">Экономика</a>
            <a href="#roadmap">План</a>
          </nav>

          <div className="pitch-header-actions">
            <button
              className="pitch-icon-button"
              type="button"
              aria-label="Распечатать презентацию"
              title="Распечатать презентацию"
              onClick={printPitch}
            >
              <Printer size={19} />
            </button>
            <a className="pitch-button pitch-button-compact pitch-button-light" href="/">
              Панель управления
              <ArrowRight size={17} />
            </a>
            <button
              className="pitch-menu-button"
              type="button"
              aria-label={menuOpen ? "Закрыть меню" : "Открыть меню"}
              aria-expanded={menuOpen}
              aria-controls="pitch-mobile-nav"
              onClick={() => setMenuOpen((open) => !open)}
            >
              {menuOpen ? <X size={22} /> : <Menu size={22} />}
            </button>
          </div>
        </div>

        <nav
          id="pitch-mobile-nav"
          className={`pitch-mobile-nav ${menuOpen ? "open" : ""}`}
          aria-label="Мобильная навигация"
        >
          <a href="#idea" onClick={closeMenu}>Идея</a>
          <a href="#product" onClick={closeMenu}>Продукт</a>
          <a href="#market" onClick={closeMenu}>Рынок</a>
          <a href="#economics" onClick={closeMenu}>Экономика</a>
          <a href="#roadmap" onClick={closeMenu}>План</a>
          <a href="/" onClick={closeMenu}>Панель управления</a>
        </nav>
      </header>

      <main id="pitch-main">
        <section className="pitch-hero" aria-labelledby="pitch-title">
          <div className="pitch-hero-overlay" aria-hidden="true" />
          <div className="pitch-container pitch-hero-content">
            <div className="pitch-hero-copy">
              <div className="pitch-status">
                <span className="pitch-status-dot" aria-hidden="true" />
                Локальный MVP v0.4 · startup vision
              </div>
              <h1 id="pitch-title">CookBot</h1>
              <p className="pitch-hero-lead">
                Роботизированная кухня, которая превращает рецепт в проверенный план действий
                и берёт на себя повторяемую работу.
              </p>
              <p className="pitch-hero-detail">
                Роборука, компьютерное зрение и локальный safety-контур в одной модульной станции.
              </p>
              <div className="pitch-hero-actions">
                <a className="pitch-button pitch-button-primary" href="#product">
                  Посмотреть продукт
                  <ArrowRight size={19} />
                </a>
                <a className="pitch-button pitch-button-ghost" href="#pilot">
                  План первого пилота
                </a>
              </div>
            </div>
          </div>
          <span className="pitch-concept-label">Визуализация продуктового сценария</span>
        </section>

        <section className="pitch-proof-strip" aria-label="Ключевые свойства продукта">
          <div className="pitch-container pitch-proof-grid">
            <div><strong>Local-first</strong><span>управление без облака</span></div>
            <div><strong>Safety-gated</strong><span>AI не управляет моторами напрямую</span></div>
            <div><strong>Modular</strong><span>рука, камера, инструменты, рецепты</span></div>
            <div><strong>Open prototype</strong><span>UNO Q + Mega + PWA</span></div>
          </div>
        </section>

        <section className="pitch-section pitch-idea" id="idea">
          <div className="pitch-container">
            <div className="pitch-section-heading pitch-section-heading-wide">
              <span className="pitch-eyebrow">Видение</span>
              <h2>Готовка должна масштабироваться как программное обеспечение</h2>
              <p>
                Сегодня бытовая кухня каждый раз требует внимания человека. CookBot превращает
                физическую работу в набор проверяемых операций: увидеть, взять, переместить,
                дозировать, перемешать и подтвердить результат.
              </p>
            </div>

            <div className="pitch-idea-split">
              <article className="pitch-argument pitch-argument-problem">
                <span>Проблема</span>
                <h3>Кухонная автоматизация слишком специализирована</h3>
                <p>
                  Отдельный прибор умеет одну операцию. Человек по-прежнему переносит продукты,
                  меняет инструменты и контролирует последовательность.
                </p>
              </article>
              <article className="pitch-argument pitch-argument-solution">
                <span>Решение</span>
                <h3>Одна программируемая станция для многих сценариев</h3>
                <p>
                  Роборука работает с организованной кухонной зоной, а программный слой связывает
                  рецепт, зрение, движение и правила безопасности.
                </p>
              </article>
            </div>

            <div className="pitch-principles">
              {productPrinciples.map(({ icon: Icon, title, text }) => (
                <article className="pitch-principle" key={title}>
                  <Icon size={25} aria-hidden="true" />
                  <h3>{title}</h3>
                  <p>{text}</p>
                </article>
              ))}
            </div>
          </div>
        </section>

        <section className="pitch-section pitch-workflow" aria-labelledby="workflow-title">
          <div className="pitch-container">
            <div className="pitch-section-heading">
              <span className="pitch-eyebrow">Как это работает</span>
              <h2 id="workflow-title">AI предлагает. Система проверяет. Робот исполняет.</h2>
            </div>
            <div className="pitch-workflow-grid">
              {workflow.map(({ index, icon: Icon, title, text }) => (
                <article className="pitch-workflow-step" key={index}>
                  <div className="pitch-workflow-topline">
                    <span>{index}</span>
                    <Icon size={24} aria-hidden="true" />
                  </div>
                  <h3>{title}</h3>
                  <p>{text}</p>
                </article>
              ))}
            </div>
          </div>
        </section>

        <section className="pitch-section pitch-product" id="product">
          <div className="pitch-container pitch-product-grid">
            <div className="pitch-product-copy">
              <span className="pitch-eyebrow pitch-eyebrow-on-dark">Продукт сегодня</span>
              <h2>Не презентация вместо продукта. Уже работающий контур.</h2>
              <p>
                CookBot v0.4 запускается полностью локально и позволяет развивать управление,
                рецепты и безопасность до подключения финальной механики.
              </p>
              <ul className="pitch-check-list">
                {currentProduct.map((item) => (
                  <li key={item}>
                    <Check size={18} aria-hidden="true" />
                    <span>{item}</span>
                  </li>
                ))}
              </ul>
              <a className="pitch-button pitch-button-primary" href="/">
                Открыть локальный MVP
                <ArrowRight size={19} />
              </a>
            </div>

            <div className="pitch-system-view" aria-label="Архитектура CookBot">
              <div className="pitch-system-header">
                <div>
                  <span>COOKBOT / SYSTEM</span>
                  <strong>Local control stack</strong>
                </div>
                <span className="pitch-live-indicator">SIM READY</span>
              </div>
              <div className="pitch-system-layers">
                <div className="pitch-system-layer">
                  <Server size={22} aria-hidden="true" />
                  <div><strong>UNO Q</strong><span>FastAPI · recipes · safety</span></div>
                  <CheckCircle2 size={19} aria-hidden="true" />
                </div>
                <div className="pitch-system-layer">
                  <Cpu size={22} aria-hidden="true" />
                  <div><strong>Arduino Mega</strong><span>motion · limits · ESTOP</span></div>
                  <CheckCircle2 size={19} aria-hidden="true" />
                </div>
                <div className="pitch-system-layer">
                  <Camera size={22} aria-hidden="true" />
                  <div><strong>Vision</strong><span>snapshot · inspection · feedback</span></div>
                  <span className="pitch-layer-state">MOCK</span>
                </div>
                <div className="pitch-system-layer">
                  <Bot size={22} aria-hidden="true" />
                  <div><strong>Robot cell</strong><span>axes · gripper · workspace</span></div>
                  <span className="pitch-layer-state">GATED</span>
                </div>
              </div>
              <div className="pitch-system-metrics">
                <div><strong>85</strong><span>автотестов</span></div>
                <div><strong>5</strong><span>demo-рецептов</span></div>
                <div><strong>4</strong><span>firmware-сборки</span></div>
              </div>
            </div>
          </div>
        </section>

        <section className="pitch-section pitch-moat" aria-labelledby="moat-title">
          <div className="pitch-container pitch-moat-grid">
            <div className="pitch-moat-copy">
              <span className="pitch-eyebrow">Защита продукта</span>
              <h2 id="moat-title">Преимущество накапливается в проверенном поведении</h2>
              <p>
                Роборуку и контроллер можно заменить. Сложнее повторить библиотеку действий,
                калибровок, safety-доказательств и надёжных рецептов, которая растёт с каждым пилотом.
              </p>
            </div>
            <div className="pitch-moat-list">
              {defensibility.map(({ icon: Icon, title, text }, index) => (
                <article key={title}>
                  <span>{String(index + 1).padStart(2, "0")}</span>
                  <Icon size={23} aria-hidden="true" />
                  <div>
                    <h3>{title}</h3>
                    <p>{text}</p>
                  </div>
                </article>
              ))}
            </div>
          </div>
        </section>

        <section className="pitch-section pitch-market" id="market">
          <div className="pitch-container">
            <div className="pitch-section-heading pitch-section-heading-wide">
              <span className="pitch-eyebrow">Выход на рынок</span>
              <h2>Начинаем не со всей кухни, а с одной измеримой задачи</h2>
              <p>
                Первый продукт должен работать в организованной среде, давать повторяемый результат
                и экономить время оператора. Домашняя универсальность строится поверх доказанного ядра.
              </p>
            </div>
            <div className="pitch-audience-grid">
              {audiences.map(({ icon: Icon, label, title, text }) => (
                <article className="pitch-audience-card" key={title}>
                  <div className="pitch-card-icon"><Icon size={25} aria-hidden="true" /></div>
                  <span>{label}</span>
                  <h3>{title}</h3>
                  <p>{text}</p>
                </article>
              ))}
            </div>
          </div>
        </section>

        <section className="pitch-section pitch-business" aria-labelledby="business-title">
          <div className="pitch-container">
            <div className="pitch-section-heading">
              <span className="pitch-eyebrow">Бизнес-модель</span>
              <h2 id="business-title">Оборудование создаёт точку входа. ПО расширяет ценность.</h2>
              <p>
                Коммерческая гипотеза: платный пилот, затем продажа или аренда станции
                с регулярным ПО и сервисом. Цена определяется после BOM и данных реального цикла.
              </p>
            </div>
            <div className="pitch-business-grid">
              {businessLines.map(({ icon: Icon, title, text }) => (
                <article key={title}>
                  <Icon size={26} aria-hidden="true" />
                  <h3>{title}</h3>
                  <p>{text}</p>
                </article>
              ))}
            </div>
          </div>
        </section>

        <section className="pitch-section pitch-economics" id="economics">
          <div className="pitch-container">
            <div className="pitch-section-heading pitch-section-heading-wide">
              <span className="pitch-eyebrow">Экономика пилота</span>
              <h2>Сначала считаем время оператора, потом цену продукта</h2>
              <p>
                Настройте сценарий конкретной кухни. Это калькулятор гипотезы, а не финансовый
                прогноз: он показывает верхнюю границу ценности только от высвобождённого времени.
              </p>
            </div>

            <div className="pitch-economics-grid">
              <div className="pitch-calculator" aria-label="Параметры экономического сценария">
                <div className="pitch-calculator-title">
                  <Calculator size={24} aria-hidden="true" />
                  <div>
                    <strong>Допущения пилота</strong>
                    <span>Изменяются локально в браузере</span>
                  </div>
                </div>
                <div className="pitch-slider-list">
                  {economicsInputs.map((item) => (
                    <div className="pitch-slider" key={item.id}>
                      <label htmlFor={item.id}>{item.label}</label>
                      <div className="pitch-slider-value">
                        <input
                          id={`${item.id}-number`}
                          type="number"
                          min={item.min}
                          max={item.max}
                          step={item.step}
                          value={item.value}
                          aria-label={`${item.label}, точное значение`}
                          onChange={(event) => item.onChange(
                            Math.min(item.max, Math.max(item.min, Number(event.target.value)))
                          )}
                        />
                        {item.suffix && <span>{item.suffix}</span>}
                      </div>
                      <input
                        id={item.id}
                        type="range"
                        min={item.min}
                        max={item.max}
                        step={item.step}
                        value={item.value}
                        aria-label={item.label}
                        onChange={(event) => item.onChange(
                          Math.min(item.max, Math.max(item.min, Number(event.target.value)))
                        )}
                      />
                    </div>
                  ))}
                </div>
              </div>

              <div className="pitch-economics-result" aria-live="polite">
                <div className="pitch-result-header">
                  <span>Сценарный эффект</span>
                  <Clock3 size={24} aria-hidden="true" />
                </div>
                <div className="pitch-result-primary">
                  <strong>{monthlyHours.toLocaleString("ru-RU", { maximumFractionDigits: 1 })}</strong>
                  <span>часов оператора в месяц</span>
                </div>
                <div className="pitch-result-values">
                  <div>
                    <span>В месяц</span>
                    <strong>{rubles.format(Math.round(monthlyLaborValue))} ₽</strong>
                  </div>
                  <div>
                    <span>В год</span>
                    <strong>{rubles.format(Math.round(annualLaborValue))} ₽</strong>
                  </div>
                </div>
                <p>
                  Не учитывает стоимость станции, обслуживание, простои, электроэнергию,
                  ингредиенты и изменение производительности. Решение о ROI принимается по данным пилота.
                </p>
              </div>
            </div>
          </div>
        </section>

        <section className="pitch-section pitch-pilot" id="pilot">
          <div className="pitch-container pitch-pilot-grid">
            <div>
              <span className="pitch-eyebrow pitch-eyebrow-on-dark">Первый пилот</span>
              <h2>Одна станция. Три сценария. Измеримый результат.</h2>
              <p>
                Пилот не обещает автономный ресторан. Он доказывает надёжность базовых действий
                в реальной кухонной среде под наблюдением оператора.
              </p>
            </div>
            <div className="pitch-pilot-targets">
              <div><Route size={22} /><span>Повторяемость траектории и возврата</span></div>
              <div><Zap size={22} /><span>Время цикла и участие оператора</span></div>
              <div><Utensils size={22} /><span>Три cold-prep сценария без нагрева</span></div>
              <div><ShieldCheck size={22} /><span>Нулевая возможность обойти safety gate</span></div>
            </div>
          </div>
          <div className="pitch-container pitch-pilot-gates" aria-label="Критерии перехода пилота">
            <div className="pitch-pilot-gates-label">
              <Target size={22} aria-hidden="true" />
              <span>Go / no-go критерии этапа</span>
            </div>
            <div><strong>100</strong><span>контрольных циклов</span></div>
            <div><strong>≥95%</strong><span>успешных cold-prep циклов</span></div>
            <div><strong>≥30%</strong><span>меньше активного времени оператора</span></div>
            <div><strong>0</strong><span>обходов safety gate</span></div>
          </div>
        </section>

        <section className="pitch-section pitch-partners" aria-labelledby="partners-title">
          <div className="pitch-container">
            <div className="pitch-section-heading pitch-section-heading-wide">
              <span className="pitch-eyebrow">Следующий шаг</span>
              <h2 id="partners-title">Ищем не массовый рынок, а правильную площадку для доказательства</h2>
              <p>
                Ближайшая задача CookBot: собрать одну воспроизводимую ячейку и провести
                измеримый cold-prep пилот вместе с партнёром, который знает реальный процесс.
              </p>
            </div>
            <div className="pitch-partner-grid">
              {pilotPartners.map(({ icon: Icon, title, text }) => (
                <article key={title}>
                  <Icon size={25} aria-hidden="true" />
                  <h3>{title}</h3>
                  <p>{text}</p>
                </article>
              ))}
            </div>
          </div>
        </section>

        <section className="pitch-section pitch-roadmap" id="roadmap">
          <div className="pitch-container">
            <div className="pitch-section-heading">
              <span className="pitch-eyebrow">Дорожная карта</span>
              <h2>От проверяемого прототипа к кухонному продукту</h2>
            </div>
            <div className="pitch-roadmap-list">
              {roadmap.map((item, index) => (
                <article className="pitch-roadmap-item" key={item.phase}>
                  <div className="pitch-roadmap-marker">
                    <span>{String(index + 1).padStart(2, "0")}</span>
                  </div>
                  <div className="pitch-roadmap-phase">{item.phase}</div>
                  <div>
                    <h3>{item.title}</h3>
                    <p>{item.text}</p>
                  </div>
                </article>
              ))}
            </div>
          </div>
        </section>

        <section className="pitch-section pitch-safety" aria-labelledby="safety-title">
          <div className="pitch-container pitch-safety-grid">
            <div className="pitch-safety-icon"><ShieldCheck size={42} aria-hidden="true" /></div>
            <div>
              <span className="pitch-eyebrow">Принцип продукта</span>
              <h2 id="safety-title">Сначала предсказуемость. Потом автономность.</h2>
              <p>
                Нагрев, ножи, силовые реле и непроверенные движения не входят в текущий autonomous
                контур. Реальное движение открывается только после аппаратного ESTOP, концевиков,
                калибровки и документированной проверки рабочей зоны.
              </p>
            </div>
          </div>
        </section>

        <section className="pitch-final-cta">
          <div className="pitch-container">
            <span className="pitch-eyebrow pitch-eyebrow-on-dark">CookBot</span>
            <h2>Начинаем с одной операции.<br />Строим новую кухонную платформу.</h2>
            <p>Локальный MVP уже готов для демонстрации архитектуры и развития hardware-пилота.</p>
            <div className="pitch-final-actions">
              <a className="pitch-button pitch-button-primary" href="/">
                Запустить демо
                <ArrowRight size={19} />
              </a>
              <a className="pitch-button pitch-button-ghost" href="#pitch-main">
                Вернуться наверх
              </a>
            </div>
          </div>
        </section>
      </main>

      <footer className="pitch-footer">
        <div className="pitch-container pitch-footer-inner">
          <div className="pitch-brand pitch-brand-footer">
            <span className="pitch-brand-mark" aria-hidden="true"><Bot size={20} /></span>
            <span>CookBot</span>
          </div>
          <p>Локальный продуктовый прототип · не готов для автономного приготовления пищи</p>
          <a href="/">Product console <ArrowRight size={16} /></a>
        </div>
      </footer>
    </div>
  );
}
