using System;
using UnityEngine.UIElements;

namespace BigG
{
    /// <summary>One selectable line of the menu. The selected one turns into a yellow numberplate (see MainMenu.uss).</summary>
    public class MenuEntry : VisualElement
    {
        public event Action Submitted;

        public MenuEntry(string text, Action onSubmit)
        {
            focusable = true;
            AddToClassList("item");
            var label = new Label(text) { pickingMode = PickingMode.Ignore };
            label.AddToClassList("item__label");
            Add(label);

            Submitted += onSubmit;
            RegisterCallback<PointerEnterEvent>(_ => Focus());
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
            RegisterCallback<PointerEnterEvent>(_ => Focus());
            RegisterCallback<NavigationSubmitEvent>(evt => { Step(1); evt.StopPropagation(); });
        }

        Label Arrow(string glyph, int direction)
        {
            var arrow = new Label(glyph);
            arrow.AddToClassList("option__arrow");
            arrow.RegisterCallback<ClickEvent>(_ => Step(direction));
            return arrow;
        }

        public void Step(int direction)
        {
            step(direction);
            Refresh();
        }

        void Refresh()
        {
            if (value != null) value.text = readText();
            if (bars == null) return;
            int level = readLevel();
            for (int i = 0; i < bars.Length; i++) bars[i].EnableInClassList("meter__bar--on", i < level);
        }
    }
}
