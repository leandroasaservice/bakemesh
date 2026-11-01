# pytest's importlib mode names meshkit/tests/* modules `meshkit.tests.*`, and would shadow the real package
# with the repository folder of the same name; importing the package first keeps the real one in sys.modules. The
# same holds for meshportal/tests.
import meshkit  # noqa: F401
import meshportal  # noqa: F401
