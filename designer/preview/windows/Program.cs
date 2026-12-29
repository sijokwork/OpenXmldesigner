// Single request on stdin. No XamlReader, reflection, URI loading or project assemblies.
using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Text.Json;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Media;
using System.Windows.Media.Imaging;
using System.Xml;
using System.Xml.Linq;

static class Program
{
    const string Presentation = "http://schemas.microsoft.com/winfx/2006/xaml/presentation";
    static readonly List<FrameworkElement> elements = new();

    static double Number(string value)
    {
        var n = double.Parse(value, CultureInfo.InvariantCulture);
        if (!double.IsFinite(n) || n < 0 || n > 16384) throw new InvalidDataException("Dimension out of range");
        return n;
    }

    static FrameworkElement Build(XElement xml, int depth)
    {
        if (depth > 48 || elements.Count >= 2000 || xml.Name.NamespaceName != Presentation)
            throw new InvalidDataException("Unsupported namespace or document size");
        FrameworkElement item = xml.Name.LocalName switch {
            "Grid" => new Grid(), "StackPanel" => new StackPanel(), "Canvas" => new Canvas(),
            "Border" => new Border(), "Button" => new Button(), "TextBlock" => new TextBlock(),
            "TextBox" => new TextBox(), "CheckBox" => new CheckBox(),
            _ => throw new InvalidDataException("Unsupported element: " + xml.Name.LocalName)
        };
        elements.Add(item);
        foreach (var a in xml.Attributes())
        {
            if (a.IsNamespaceDeclaration || a.Name == XName.Get("Name","http://schemas.microsoft.com/winfx/2006/xaml")) continue;
            if (a.Name.NamespaceName != "" || a.Value.StartsWith("{"))
                throw new InvalidDataException("Unsupported namespace or markup expression");
            switch (a.Name.LocalName)
            {
                case "Name": break;
                case "Width": item.Width = Number(a.Value); break;
                case "Height": item.Height = Number(a.Value); break;
                case "Canvas.Left": Canvas.SetLeft(item, Number(a.Value)); break;
                case "Canvas.Top": Canvas.SetTop(item, Number(a.Value)); break;
                case "Margin": item.Margin = new Thickness(Number(a.Value)); break;
                case "Orientation" when item is StackPanel stack:
                    stack.Orientation = Enum.Parse<Orientation>(a.Value); break;
                case "Content" when item is ContentControl control: control.Content = a.Value; break;
                case "Text" when item is TextBlock block: block.Text = a.Value; break;
                case "Text" when item is TextBox box: box.Text = a.Value; break;
                case "FontSize": item.SetValue(Control.FontSizeProperty, Number(a.Value)); break;
                case "Background":
                case "Foreground":
                    if (!System.Text.RegularExpressions.Regex.IsMatch(a.Value, "^#[0-9A-Fa-f]{6}([0-9A-Fa-f]{2})?$"))
                        throw new InvalidDataException("Use hexadecimal colours");
                    var brush = new SolidColorBrush((Color)ColorConverter.ConvertFromString(a.Value));
                    if (a.Name.LocalName == "Foreground") item.SetValue(Control.ForegroundProperty, brush);
                    else if (item is Panel p) p.Background = brush;
                    else if (item is Border b) b.Background = brush;
                    else item.SetValue(Control.BackgroundProperty, brush);
                    break;
                default: throw new InvalidDataException("Unsupported attribute: " + a.Name.LocalName);
            }
        }
        foreach (var node in xml.Nodes())
        {
            if (node is XComment) continue;
            if (node is not XElement child) throw new InvalidDataException("Use text attributes");
            var element = Build(child, depth+1);
            if (item is Panel panel) panel.Children.Add(element);
            else if (item is Border border && border.Child == null) border.Child = element;
            else throw new InvalidDataException("Unsupported child");
        }
        return item;
    }

    [STAThread]
    static void Main()
    {
        try
        {
            using var input = JsonDocument.Parse(Console.ReadLine() ?? "");
            var req = input.RootElement;
            int w = req.GetProperty("width").GetInt32(), h = req.GetProperty("height").GetInt32();
            if (req.GetProperty("version").GetInt32()!=1 || w<1 || h<1 || w>4096 || h>4096)
                throw new InvalidDataException("Invalid request version or dimensions");
            using var reader = XmlReader.Create(new StringReader(req.GetProperty("xaml").GetString()!),
                new XmlReaderSettings { DtdProcessing = DtdProcessing.Prohibit, XmlResolver = null, MaxCharactersInDocument = 1000000 });
            var root = Build(XElement.Load(reader), 0);
            var frame = new Border { Child = root, Background = req.GetProperty("theme").GetString()=="Dark" ? Brushes.Black : Brushes.White };
            frame.Measure(new Size(w,h));
            frame.Arrange(new Rect(0,0,w,h));
            frame.UpdateLayout();
            var bounds = elements.ConvertAll(item => {
                var pos = item.TranslatePoint(new Point(),frame);
                return new [] {pos.X,pos.Y,item.ActualWidth,item.ActualHeight};
            });
            var bitmap = new RenderTargetBitmap(w,h,96,96,PixelFormats.Pbgra32);
            bitmap.Render(frame);
            var png = new PngBitmapEncoder();
            png.Frames.Add(BitmapFrame.Create(bitmap));
            using var bytes = new MemoryStream();
            png.Save(bytes);
            Console.WriteLine(JsonSerializer.Serialize(new {version=1,png=bytes.ToArray(),bounds}));
        }
        catch(Exception e) { Console.WriteLine(JsonSerializer.Serialize(new {version=1,error=e.Message})); }
    }
}
