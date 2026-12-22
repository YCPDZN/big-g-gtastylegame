using System;
using UnityEngine.UIElements;

namespace BigG
{
    /// <summary>One selectable line of the menu. The selected one turns into a yellow numberplate (see MainMenu.uss).</summary>
    public class MenuEntry : VisualElement
    {
        readonly Label label;
        Label detail;

        public event Action Submitted;

        public string Text { get => label.text; set => label.text = value; }

        /// <summary>A second, smaller line.</summary>
        public string Detail
        {
            get => detail?.text;
            set
            {
                if (detail == null)
                {
                    Add(detail = new Label { pickingMode = PickingMode.Ignore, enableRichText = false });
                    detail.AddToClassList("item__detail");
                    AddToClassList("item--detailed");
                }
                detail.text = value;
            }
        }

        public MenuEntry(string text, Action onSubmit)
        {
            focusable = true;
            AddToClassList("item");
            label = new Label(text) { pickingMode = PickingMode.Ignore, enableRichText = false };
            label.AddToClassList("item__label");
            Add(label);

            Submitted += onSubmit;
            RegisterCallback<PointerEnterEvent>(_ => { if (!TextRow.Typing) Focus(); });
            RegisterCallback<ClickEvent>(_ => Submit());
            RegisterCallback<NavigationSubmitEvent>(evt => { Submit(); evt.StopPropagation(); });
        }

        void Submit() => Submitted?.Invoke();
    }

    /// <summary>A setting: label, value, and arrows. Left/right (or clicking the arrows) changes it.</summary>
    public class OptionRow : VisualElement
    {
        readonly Action<int> step;
        readonly Func<string> readText;
        readonly Func<int> readLevel;
        readonly Label value;
        readonly VisualElement[] bars;
        VisualElement swatch;
        Func<UnityEngine.Color> readColour;

        public OptionRow(string text, Func<string> readText, Action<int> step) : this(text, step)
        {
            this.readText = readText;
            Insert(2, value = new Label { pickingMode = PickingMode.Ignore });
            value.AddToClassList("option__value");
            Refresh();
        }

        public OptionRow(string text, Func<int> readLevel, Action<int> step) : this(text, step)
        {
            this.readLevel = readLevel;
            var meter = new VisualElement { pickingMode = PickingMode.Ignore };
            meter.AddToClassList("meter");
            bars = new VisualElement[10];
            for (int i = 0; i < bars.Length; i++)
            {
                bars[i] = new VisualElement { pickingMode = PickingMode.Ignore };
                bars[i].AddToClassList("meter__bar");
                meter.Add(bars[i]);
            }
            Insert(2, meter);
            Refresh();
        }

        OptionRow(string text, Action<int> step)
        {
            this.step = step;
            focusable = true;
            AddToClassList("option");
            var label = new Label(text) { pickingMode = PickingMode.Ignore };
            label.AddToClassList("option__label");
            Add(label);
            Add(Arrow("\u2039", -1));
            Add(Arrow("\u203A", 1));
            RegisterCallback<PointerEnterEvent>(_ => { if (!TextRow.Typing) Focus(); });
            RegisterCallback<NavigationSubmitEvent>(evt => { Step(1); evt.StopPropagation(); });
        }

        Label Arrow(string glyph, int direction)
        {
            var arrow = new Label(glyph);
            arrow.AddToClassList("option__arrow");
            arrow.RegisterCallback<ClickEvent>(_ => Step(direction));
            return arrow;
        }

        /// <summary>Shows a dab of colour beside the value.</summary>
        public OptionRow WithSwatch(Func<UnityEngine.Color> read)
        {
            readColour = read;
            Insert(1, swatch = new VisualElement { pickingMode = PickingMode.Ignore });
            swatch.AddToClassList("option__swatch");
            AddToClassList("option--long");
            Refresh();
            return this;
        }

        public void Step(int direction)
        {
            step(direction);
            Refresh();
        }

        public void Refresh()
        {
            if (swatch != null) swatch.style.backgroundColor = readColour();
            if (value != null) value.text = readText();
            if (bars == null) return;
            int level = readLevel();
            for (int i = 0; i < bars.Length; i++) bars[i].EnableInClassList("meter__bar--on", i < level);
        }
    }

    /// <summary>
    /// Something the player can type. Enter (or a click) starts, Enter again keeps it and Esc puts it back. Left and right offer
    /// something ready-made, so it can be used from a gamepad as well.
    /// </summary>
    public class TextRow : VisualElement
    {
        readonly Func<string> read;
        readonly Action<string> write;
        readonly Action<int> suggest;
        readonly string empty;
        readonly Label value;
        readonly TextField field;
        static TextRow typing;
        static float stopped = -1f;

        /// <summary>True while somebody is typing, and for a moment after: the Enter or Esc that ended it isn't meant for the menu.</summary>
        public static bool Typing => (typing != null && typing.panel != null) || UnityEngine.Time.unscaledTime - stopped < 0.2f;

        [UnityEngine.RuntimeInitializeOnLoadMethod(UnityEngine.RuntimeInitializeLoadType.SubsystemRegistration)]
        static void Reset()
        {
            typing = null;
            stopped = -1f;
        }

        public TextRow(string text, int length, string whenEmpty, Func<string> read, Action<string> write, Action<int> suggest)
        {
            this.read = read;
            this.write = write;
            this.suggest = suggest;
            empty = whenEmpty;
            focusable = true;
            AddToClassList("option");
            AddToClassList("option--text");
            var label = new Label(text) { pickingMode = PickingMode.Ignore };
            label.AddToClassList("option__label");
            Add(label);
            Add(value = new Label { pickingMode = PickingMode.Ignore, enableRichText = false });
            value.AddToClassList("option__value");
            Add(field = new TextField { maxLength = length });
            field.AddToClassList("option__field");
            field.style.display = DisplayStyle.None;

            RegisterCallback<PointerEnterEvent>(_ => { if (!Typing) Focus(); });
            RegisterCallback<ClickEvent>(_ => Begin());
            RegisterCallback<NavigationSubmitEvent>(evt =>
            {
                Begin();
                evt.StopPropagation();
            });
            field.RegisterCallback<KeyDownEvent>(evt =>
            {
                if (evt.keyCode is UnityEngine.KeyCode.Return or UnityEngine.KeyCode.KeypadEnter) End(true);
                else if (evt.keyCode == UnityEngine.KeyCode.Escape) End(false);
                else return;
                evt.StopPropagation();
            }, TrickleDown.TrickleDown);
            field.RegisterCallback<FocusOutEvent>(_ => End(true));
            Refresh();
        }

        void Begin()
        {
            if (Typing) return;
            typing = this;
            field.SetValueWithoutNotify(read());
            field.style.display = DisplayStyle.Flex;
            value.style.display = DisplayStyle.None;
            field.schedule.Execute(() =>
            {
                field.Focus();
                field.SelectAll();
            });
        }

        void End(bool keep)
        {
            if (typing != this) return;
            typing = null;
            stopped = UnityEngine.Time.unscaledTime;
            if (keep) write(field.value);
            field.style.display = DisplayStyle.None;
            value.style.display = DisplayStyle.Flex;
            Refresh();
            schedule.Execute(() => { if (panel != null) Focus(); });
        }

        public void Suggest(int direction)
        {
            suggest(direction);
            Refresh();
        }

        public void Refresh()
        {
            string text = read();
            value.text = string.IsNullOrEmpty(text) ? empty : text;
            value.EnableInClassList("option__value--empty", string.IsNullOrEmpty(text));
        }
    }
}
