// Minimal NUnit surface used by the demo tests. Lives outside Assets/ so Unity
// never compiles it; the real Unity run uses the actual nunit.framework.dll.
using System;

namespace NUnit.Framework
{
    [AttributeUsage(AttributeTargets.Method, AllowMultiple = true)]
    public sealed class TestAttribute : Attribute
    {
    }

    [AttributeUsage(AttributeTargets.Method)]
    public sealed class SetUpAttribute : Attribute
    {
    }

    [AttributeUsage(AttributeTargets.Method)]
    public sealed class TearDownAttribute : Attribute
    {
    }

    [AttributeUsage(AttributeTargets.Class)]
    public sealed class TestFixtureAttribute : Attribute
    {
    }

    public class AssertionException : Exception
    {
        public AssertionException(string message) : base(message)
        {
        }
    }

    public static class Assert
    {
        public static void AreEqual(object expected, object actual, string message = null)
        {
            if (!Equals(expected, actual))
            {
                throw new AssertionException(
                    (message ?? "Values are not equal") +
                    "\n  Expected: " + Format(expected) +
                    "\n  But was:  " + Format(actual));
            }
        }

        public static void AreEqual(double expected, double actual, double delta, string message = null)
        {
            if (Math.Abs(expected - actual) > delta)
            {
                throw new AssertionException(
                    (message ?? "Values differ beyond delta") +
                    "\n  Expected: " + Format(expected) + " +/- " + Format(delta) +
                    "\n  But was:  " + Format(actual));
            }
        }

        public static void AreNotEqual(object expected, object actual, string message = null)
        {
            if (Equals(expected, actual))
            {
                throw new AssertionException(
                    (message ?? "Values are equal") + "\n  Value: " + Format(actual));
            }
        }

        public static void IsTrue(bool condition, string message = null)
        {
            if (!condition) throw new AssertionException(message ?? "Expected true but was false");
        }

        public static void IsFalse(bool condition, string message = null)
        {
            if (condition) throw new AssertionException(message ?? "Expected false but was true");
        }

        public static void IsNull(object value, string message = null)
        {
            if (value != null) throw new AssertionException((message ?? "Expected null") + " but was " + Format(value));
        }

        public static void IsNotNull(object value, string message = null)
        {
            if (value == null) throw new AssertionException(message ?? "Expected a non-null value");
        }

        public static void Greater(double actual, double expected, string message = null)
        {
            if (!(actual > expected))
                throw new AssertionException((message ?? "Expected greater") + ": " + Format(actual) + " > " + Format(expected));
        }

        public static void GreaterOrEqual(double actual, double expected, string message = null)
        {
            if (!(actual >= expected))
                throw new AssertionException((message ?? "Expected greater or equal") + ": " + Format(actual) + " >= " + Format(expected));
        }

        public static void Less(double actual, double expected, string message = null)
        {
            if (!(actual < expected))
                throw new AssertionException((message ?? "Expected less") + ": " + Format(actual) + " < " + Format(expected));
        }

        public static void LessOrEqual(double actual, double expected, string message = null)
        {
            if (!(actual <= expected))
                throw new AssertionException((message ?? "Expected less or equal") + ": " + Format(actual) + " <= " + Format(expected));
        }

        public static T Throws<T>(Action action, string message = null) where T : Exception
        {
            try
            {
                action();
            }
            catch (T expected)
            {
                return expected;
            }
            catch (Exception other)
            {
                throw new AssertionException(
                    (message ?? "Wrong exception type") +
                    "\n  Expected: " + typeof(T).Name +
                    "\n  But was:  " + other.GetType().Name);
            }
            throw new AssertionException(
                (message ?? "Expected exception") + "\n  Expected: " + typeof(T).Name +
                "\n  But nothing was thrown");
        }

        public static void Fail(string message = null)
        {
            throw new AssertionException(message ?? "Assert.Fail");
        }

        private static string Format(object value)
        {
            return value == null ? "null" : value.ToString();
        }
    }
}
