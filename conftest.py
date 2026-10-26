# pytest's importlib mode names meshkit/tests/* modules `meshkit.tests.*`, and would shadow the real package
# with the repository folder of the same name; importing the package first keeps the real one in sys.modules.
import meshkit  # noqa: F401
