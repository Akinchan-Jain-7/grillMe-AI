# Object-Oriented Programming

## Classes, objects and the four pillars

A class is a blueprint that defines data (attributes) and behaviour (methods); an object is an
instance of a class with its own state. The four pillars of OOP are encapsulation, abstraction,
inheritance and polymorphism.

Encapsulation bundles data with the methods that operate on it and hides internal state behind
a public interface (private fields, getters and setters, or properties). It protects
invariants: a BankAccount can refuse a withdrawal that would make the balance negative.
Abstraction exposes what an object does while hiding how it does it, for example a PaymentGateway
interface with a charge() method, regardless of the provider behind it.

## Inheritance and composition

Inheritance lets a subclass reuse and extend a parent class ("is-a": a Dog is an Animal). Types
include single, multilevel, hierarchical and multiple inheritance. Multiple inheritance can
cause the diamond problem when two parents define the same method; C++ uses virtual
inheritance, Java forbids multiple class inheritance but allows multiple interfaces, and Python
resolves it with the method resolution order (C3 linearisation).

Composition builds objects from other objects ("has-a": a Car has an Engine). "Favour
composition over inheritance" because deep hierarchies are rigid and fragile: a change in a
base class can break every subclass, and subclasses inherit behaviour they may not want.
Composition lets you swap parts at runtime, as in the strategy pattern.

## Polymorphism, overloading and overriding

Polymorphism means one interface with many implementations: code that calls shape.area()
works for circles and rectangles alike. Compile-time (static) polymorphism is method
overloading: same name, different parameter lists, resolved by the compiler (Java, C++).
Runtime (dynamic) polymorphism is method overriding: a subclass provides its own version of a
parent method, and the call is dispatched based on the object's actual type, typically through
a virtual method table. Python has no classic overloading; it uses default arguments, *args and
duck typing ("if it walks like a duck"), where any object with the right methods works.

## Abstract classes and interfaces

An abstract class cannot be instantiated; it can contain both implemented methods and abstract
methods that subclasses must implement, plus shared state. An interface (Java, C#, TypeScript)
declares a contract of methods without state; a class can implement many interfaces. Use an
abstract class when subclasses share code and a clear "is-a" relationship; use an interface to
describe a capability that unrelated classes can have (Comparable, Serializable). In Python,
the abc module provides abstract base classes, and typing.Protocol describes structural
interfaces checked by type checkers.

## SOLID principles

Single responsibility: a class should have one reason to change (separate report generation
from report storage). Open/closed: open for extension, closed for modification (add a new
payment method by adding a class, not by editing a long if/else chain). Liskov substitution:
a subclass must be usable anywhere its parent is expected without breaking behaviour (the
classic counterexample is a Square that inherits from Rectangle and breaks setWidth).
Interface segregation: prefer several small, specific interfaces over one large one so clients
do not depend on methods they never use. Dependency inversion: high-level modules depend on
abstractions, not concrete implementations, which enables dependency injection and easy testing
with fakes.

## Common design patterns

Creational patterns: Singleton (one shared instance, such as configuration; overuse hides
dependencies and hurts testing), Factory (create objects without exposing the concrete class)
and Builder (construct complex objects step by step). Structural patterns: Adapter (make an
incompatible interface fit), Decorator (add behaviour by wrapping an object), Facade (simple
interface over a complex subsystem) and Proxy (control access, add caching or lazy loading).
Behavioural patterns: Strategy (swap algorithms at runtime), Observer (subscribers are notified
of events), Command (wrap a request as an object to queue or undo it), and Template method (a
base class defines the steps and subclasses fill them in). In interviews, explain the problem
each pattern solves and give a real example from your own code rather than reciting
definitions.

## Low-level design approach

For a low-level design question (parking lot, library system, elevator, splitwise), clarify
requirements and constraints first, then identify the core entities (nouns) and their
behaviours (verbs), define relationships (association, aggregation, composition, inheritance),
and sketch class diagrams with key methods. Apply SOLID, choose patterns only where they
remove real complexity, and think about extensibility (new vehicle types), concurrency (two
cars taking the last spot) and error cases. Walk through one or two use cases end to end to
show the design actually works.
