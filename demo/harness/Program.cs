using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Text;
using System.Xml;

namespace PatchImpact.Shim
{
    internal sealed class TestCaseInfo
    {
        public Type Type;
        public MethodInfo Method;
        public string FullName;
        public string Name;
        public string ClassFullName;
    }

    internal sealed class TestResultInfo
    {
        public TestCaseInfo Case;
        public string Result;
        public double Duration;
        public string Message = "";
        public string Stack = "";
    }

    /// <summary>
    /// Minimal NUnit-compatible test host. Emits NUnit3 XML so the PatchImpact
    /// results pipeline is identical to a real Unity Test Framework run.
    /// </summary>
    public static class Program
    {
        public static int Main(string[] args)
        {
            string filterPath = null;
            string outPath = null;
            string platform = "EditMode";

            for (int i = 0; i < args.Length; i++)
            {
                switch (args[i])
                {
                    case "--filter":
                        if (i + 1 < args.Length) filterPath = args[++i];
                        break;
                    case "--out":
                        if (i + 1 < args.Length) outPath = args[++i];
                        break;
                    case "--platform":
                        if (i + 1 < args.Length) platform = args[++i];
                        break;
                }
            }

            if (string.IsNullOrEmpty(outPath))
            {
                Console.Error.WriteLine("usage: PatchImpactShim --filter <file> --out <xml>");
                return 2;
            }

            List<string> filters = new List<string>();
            if (!string.IsNullOrEmpty(filterPath) && File.Exists(filterPath))
            {
                filters = File.ReadAllLines(filterPath)
                    .Select(l => l.Trim())
                    .Where(l => l.Length > 0)
                    .ToList();
            }

            List<TestCaseInfo> cases = Discover(filters);
            cases.Sort((a, b) => string.CompareOrdinal(a.FullName, b.FullName));

            var results = new List<TestResultInfo>();
            DateTime startedAt = DateTime.UtcNow;
            foreach (TestCaseInfo testCase in cases)
            {
                results.Add(RunOne(testCase));
            }
            DateTime finishedAt = DateTime.UtcNow;

            WriteXml(outPath, results, startedAt, finishedAt, platform);

            int failed = results.Count(r => r.Result == "Failed");
            Console.WriteLine("tests={0} passed={1} failed={2} skipped={3}",
                results.Count,
                results.Count(r => r.Result == "Passed"),
                failed,
                results.Count(r => r.Result == "Skipped"));
            return failed == 0 ? 0 : 1;
        }

        private static List<TestCaseInfo> Discover(List<string> filters)
        {
            var found = new List<TestCaseInfo>();
            Type[] types;
            try
            {
                types = Assembly.GetExecutingAssembly().GetTypes();
            }
            catch (ReflectionTypeLoadException ex)
            {
                types = ex.Types.Where(t => t != null).ToArray();
            }

            foreach (Type type in types)
            {
                if (type.IsAbstract && type.IsSealed) continue; // static helper class
                MethodInfo[] methods = type.GetMethods(
                    BindingFlags.Public | BindingFlags.NonPublic |
                    BindingFlags.Instance | BindingFlags.Static | BindingFlags.DeclaredOnly);

                string classFullName = string.IsNullOrEmpty(type.Namespace)
                    ? type.Name
                    : type.Namespace + "." + type.Name;

                foreach (MethodInfo method in methods)
                {
                    if (!IsTest(method)) continue;
                    string fullName = classFullName + "." + method.Name;
                    if (filters.Count > 0 && !Matches(fullName, classFullName, method.Name, filters)) continue;
                    found.Add(new TestCaseInfo
                    {
                        Type = type,
                        Method = method,
                        FullName = fullName,
                        Name = method.Name,
                        ClassFullName = classFullName,
                    });
                }
            }
            return found;
        }

        private static bool Matches(string fullName, string className, string methodName, List<string> filters)
        {
            foreach (string filter in filters)
            {
                if (fullName == filter) return true;
                if (fullName.StartsWith(filter + ".", StringComparison.Ordinal)) return true;
                if (className == filter) return true;
                if (className.EndsWith("." + filter, StringComparison.Ordinal)) return true;
                if (methodName == filter) return true;
            }
            return false;
        }

        private static bool IsTest(MethodInfo method)
        {
            foreach (object attr in method.GetCustomAttributes(false))
            {
                string name = attr.GetType().Name;
                if (name == "TestAttribute" || name == "UnityTestAttribute") return true;
            }
            return false;
        }

        private static bool HasAttribute(MethodInfo method, string attributeName)
        {
            foreach (object attr in method.GetCustomAttributes(false))
            {
                if (attr.GetType().Name == attributeName) return true;
            }
            return false;
        }

        private static TestResultInfo RunOne(TestCaseInfo testCase)
        {
            var info = new TestResultInfo { Case = testCase, Result = "Passed" };

            if (HasAttribute(testCase.Method, "UnityTestAttribute"))
            {
                info.Result = "Skipped";
                info.Message = "Coroutine tests are not supported by the dotnet shim runner.";
                return info;
            }

            var stopwatch = System.Diagnostics.Stopwatch.StartNew();
            object instance = null;
            try
            {
                if (!testCase.Method.IsStatic)
                {
                    instance = Activator.CreateInstance(testCase.Type);
                }

                foreach (MethodInfo setup in testCase.Type.GetMethods(
                    BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Instance))
                {
                    if (HasAttribute(setup, "SetUpAttribute"))
                    {
                        setup.Invoke(instance, null);
                    }
                }

                testCase.Method.Invoke(instance, null);
            }
            catch (TargetInvocationException tie)
            {
                info.Result = "Failed";
                Exception inner = tie.InnerException ?? tie;
                info.Message = inner.GetType().Name + ": " + inner.Message;
                info.Stack = inner.ToString();
            }
            catch (Exception ex)
            {
                info.Result = "Failed";
                info.Message = ex.GetType().Name + ": " + ex.Message;
                info.Stack = ex.ToString();
            }
            finally
            {
                stopwatch.Stop();
                info.Duration = stopwatch.Elapsed.TotalSeconds;
                if (instance != null)
                {
                    try
                    {
                        foreach (MethodInfo teardown in testCase.Type.GetMethods(
                            BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Instance))
                        {
                            if (HasAttribute(teardown, "TearDownAttribute"))
                            {
                                teardown.Invoke(instance, null);
                            }
                        }
                    }
                    catch (Exception)
                    {
                        // Tear-down failures must not mask the test outcome.
                    }
                }
            }
            return info;
        }

        private static void WriteXml(
            string outPath, List<TestResultInfo> results, DateTime startedAt, DateTime finishedAt, string platform)
        {
            string directory = Path.GetDirectoryName(Path.GetFullPath(outPath));
            if (!string.IsNullOrEmpty(directory)) Directory.CreateDirectory(directory);

            var settings = new XmlWriterSettings { Indent = true, Encoding = new UTF8Encoding(false) };
            using (XmlWriter writer = XmlWriter.Create(outPath, settings))
            {
                int failed = results.Count(r => r.Result == "Failed");
                int passed = results.Count(r => r.Result == "Passed");
                int skipped = results.Count(r => r.Result == "Skipped");

                writer.WriteStartDocument();
                writer.WriteStartElement("test-run");
                writer.WriteAttributeString("id", "2");
                writer.WriteAttributeString("testcasecount", results.Count.ToString(CultureInfo.InvariantCulture));
                writer.WriteAttributeString("result", failed > 0 ? "Failed" : "Passed");
                writer.WriteAttributeString("total", results.Count.ToString(CultureInfo.InvariantCulture));
                writer.WriteAttributeString("passed", passed.ToString(CultureInfo.InvariantCulture));
                writer.WriteAttributeString("failed", failed.ToString(CultureInfo.InvariantCulture));
                writer.WriteAttributeString("inconclusive", "0");
                writer.WriteAttributeString("skipped", skipped.ToString(CultureInfo.InvariantCulture));
                writer.WriteAttributeString("asserts", "0");
                writer.WriteAttributeString("start-time", Iso(startedAt));
                writer.WriteAttributeString("end-time", Iso(finishedAt));
                writer.WriteAttributeString("duration", Seconds((finishedAt - startedAt).TotalSeconds));

                writer.WriteStartElement("test-suite");
                writer.WriteAttributeString("type", "Assembly");
                writer.WriteAttributeString("id", "0-1000");
                writer.WriteAttributeString("name", "PatchImpactShim");
                writer.WriteAttributeString("fullname", "PatchImpactShim");
                writer.WriteAttributeString("runstate", "Runnable");
                writer.WriteAttributeString("result", failed > 0 ? "Failed" : "Passed");
                writer.WriteAttributeString("start-time", Iso(startedAt));
                writer.WriteAttributeString("end-time", Iso(finishedAt));
                writer.WriteAttributeString("duration", Seconds((finishedAt - startedAt).TotalSeconds));

                foreach (var group in results.GroupBy(r => r.Case.ClassFullName))
                {
                    int groupFailed = group.Count(r => r.Result == "Failed");
                    double groupDuration = group.Sum(r => r.Duration);
                    writer.WriteStartElement("test-suite");
                    writer.WriteAttributeString("type", "TestFixture");
                    writer.WriteAttributeString("id", "0-2" + group.Key.GetHashCode().ToString("X8"));
                    writer.WriteAttributeString("name", group.Key.Split('.').Last());
                    writer.WriteAttributeString("fullname", group.Key);
                    writer.WriteAttributeString("runstate", "Runnable");
                    writer.WriteAttributeString("result", groupFailed > 0 ? "Failed" : "Passed");
                    writer.WriteAttributeString("duration", Seconds(groupDuration));

                    foreach (TestResultInfo result in group)
                    {
                        writer.WriteStartElement("test-case");
                        writer.WriteAttributeString("id", "0-3" + result.Case.FullName.GetHashCode().ToString("X8"));
                        writer.WriteAttributeString("name", result.Case.Name);
                        writer.WriteAttributeString("fullname", result.Case.FullName);
                        writer.WriteAttributeString("methodname", result.Case.Name);
                        writer.WriteAttributeString("classname", result.Case.ClassFullName);
                        writer.WriteAttributeString("runstate", "Runnable");
                        writer.WriteAttributeString("result", result.Result);
                        writer.WriteAttributeString("duration", Seconds(result.Duration));
                        writer.WriteAttributeString("start-time", Iso(startedAt));
                        writer.WriteAttributeString("end-time", Iso(startedAt.AddSeconds(result.Duration)));

                        if (result.Result == "Failed")
                        {
                            writer.WriteStartElement("failure");
                            writer.WriteStartElement("message");
                            writer.WriteCData(result.Message);
                            writer.WriteEndElement();
                            writer.WriteStartElement("stack-trace");
                            writer.WriteCData(result.Stack);
                            writer.WriteEndElement();
                            writer.WriteEndElement();
                        }
                        else if (result.Result == "Skipped")
                        {
                            writer.WriteStartElement("reason");
                            writer.WriteStartElement("message");
                            writer.WriteCData(result.Message);
                            writer.WriteEndElement();
                            writer.WriteEndElement();
                        }

                        writer.WriteEndElement(); // test-case
                    }

                    writer.WriteEndElement(); // test-suite (fixture)
                }

                writer.WriteEndElement(); // test-suite (assembly)
                writer.WriteEndElement(); // test-run
                writer.WriteEndDocument();
            }
        }

        private static string Iso(DateTime value)
        {
            return value.ToString("yyyy-MM-ddTHH:mm:ss.fffZ", CultureInfo.InvariantCulture);
        }

        private static string Seconds(double value)
        {
            return value.ToString("0.000000", CultureInfo.InvariantCulture);
        }
    }
}
