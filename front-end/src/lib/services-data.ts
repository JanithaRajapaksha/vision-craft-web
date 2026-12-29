export interface ServicePageData {
  slug: string;
  path: string;
  metaTitle: string;
  metaDescription: string;
  keywords: string[];
  accent: "blue" | "emerald" | "indigo";
  badge: string;
  breadcrumbName: string;
  h1: string;
  intro: string;
  heroImage: string;
  heroImageAlt: string;
  secondaryImage: string;
  secondaryImageAlt: string;
  primaryCta: {
    label: string;
    href: string;
    external?: boolean;
  };
  secondaryCta: {
    label: string;
    href: string;
    external?: boolean;
  };
  offeringsHeading: string;
  offerings: Array<{
    title: string;
    description: string;
  }>;
  highlightsHeading: string;
  highlights: string[];
  useCasesHeading: string;
  useCases: Array<{
    title: string;
    description: string;
  }>;
  howToOrderHeading: string;
  steps: Array<{
    title: string;
    description: string;
  }>;
  relatedSlugs: string[];
  whatsappPrefill: string;
}

export const SERVICE_PAGES: Record<string, ServicePageData> = {
  "3d-printing": {
    slug: "3d-printing",
    path: "/services/3d-printing",
    metaTitle: "3D Printing Services in Sri Lanka (PLA+, PETG, ABS, TPU)",
    metaDescription:
      "Custom FDM 3D printing services in Sri Lanka for prototypes, enclosures, replacement parts and student projects using PLA+, PETG, ABS and TPU filaments.",
    keywords: [
      "3D printing Sri Lanka",
      "FDM 3D printing",
      "3D printing services",
      "PLA+ PETG ABS TPU Sri Lanka",
      "custom 3D printed parts",
      "rapid prototyping Sri Lanka",
    ],
    accent: "blue",
    badge: "FDM 3D Printing • Sri Lanka",
    breadcrumbName: "3D Printing",
    h1: "3D Printing Services in Sri Lanka",
    intro:
      "Vision Craft provides custom FDM 3D printing for individuals, university students, startups, engineers, and businesses across Sri Lanka. Whether you need a single mechanical prototype, a fitted electronics enclosure, or a small batch of functional parts, you can upload your STL model online or talk directly with our team.",
    heroImage: "/images/showcase_3dprint.webp",
    heroImageAlt:
      "Functional FDM 3D printed mechanical gears and brackets produced by Vision Craft in Sri Lanka",
    secondaryImage: "/images/3d_printing_services.webp",
    secondaryImageAlt:
      "Close-up of a custom 3D printed prototype component",
    primaryCta: {
      label: "Open 3D Slicer & Instant Quote",
      href: "/3d-printing",
    },
    secondaryCta: {
      label: "Enquire on WhatsApp",
      href: "https://wa.me/94754339117?text=Hi%20Vision%20Craft!%20I'd%20like%20to%20enquire%20about%203D%20printing%20services.",
      external: true,
    },
    offeringsHeading: "What We Print & Supported Materials",
    offerings: [
      {
        title: "PLA+ (Standard Prototypes)",
        description:
          "Clean surface finish, crisp geometry, and good stiffness for display models, fit-check prototypes, robotics frames, and university projects.",
      },
      {
        title: "PETG (Durable & Moisture Resistant)",
        description:
          "Stronger layer adhesion and better toughness than PLA+, suited for functional brackets, outdoor enclosures, and general mechanical components.",
      },
      {
        title: "ABS (Heat & Impact Resistance)",
        description:
          "Suitable for housings, automotive or workshop accessories, and parts exposed to higher operating temperatures or repeated handling.",
      },
      {
        title: "TPU (Flexible Filament)",
        description:
          "Rubber-like flexible parts including gaskets, cable grommets, vibration dampers, protective bumpers, and shock-absorbing mounts.",
      },
    ],
    highlightsHeading: "Key Printing Options",
    highlights: [
      "Selectable 0.20 mm standard and 0.10 mm fine-detail layer heights",
      "Adjustable infill density from 10% to 100% depending on strength needs",
      "Support generation handled automatically from your mesh geometry",
      "Online STL upload with live 3D preview and filament estimate",
      "Manual review available for large, multi-part, or non-standard STL files",
    ],
    useCasesHeading: "Common 3D Printing Use Cases",
    useCases: [
      {
        title: "University & Student Projects",
        description:
          "Robot chassis parts, sensor holders, mechanical linkages, and presentation models for engineering and STEM assignments.",
      },
      {
        title: "Product Prototypes & Enclosures",
        description:
          "Physical proof-of-concept parts and custom casings to test ergonomics, PCB mounting holes, and connector clearances before scaling.",
      },
      {
        title: "Replacement Parts & Fixtures",
        description:
          "Custom brackets, clips, knobs, jigs, and non-structural replacement components when off-the-shelf spares are unavailable locally.",
      },
    ],
    howToOrderHeading: "How to Request a 3D Print",
    steps: [
      {
        title: "Prepare your STL file",
        description:
          "Export your model in millimetres as a watertight STL file. Need help designing or fixing a mesh? Check our 3D CAD Design service.",
      },
      {
        title: "Upload & configure settings",
        description:
          "Open our 3D Slicer tool to pick PLA+, PETG, ABS, or TPU, choose 0.10 mm or 0.20 mm layer height, and adjust infill density.",
      },
      {
        title: "Confirm & collect in Sri Lanka",
        description:
          "Submit your quote request through the portal or WhatsApp, then arrange pickup from Wadduwa, Rathmalana, or Galle, or courier delivery.",
      },
    ],
    relatedSlugs: ["3d-design", "pcb-design", "engineering-projects"],
    whatsappPrefill:
      "Hi Vision Craft! I'd like to enquire about 3D printing services.",
  },
  "3d-design": {
    slug: "3d-design",
    path: "/services/3d-design",
    metaTitle: "3D CAD Design & Modelling Services in Sri Lanka",
    metaDescription:
      "Custom 3D CAD modelling, enclosure design, reverse engineering and STL mesh repair in Sri Lanka for 3D printing and product prototyping.",
    keywords: [
      "CAD design Sri Lanka",
      "3D modelling Sri Lanka",
      "custom enclosure design",
      "STL mesh repair",
      "3D design for 3D printing",
      "product prototyping Sri Lanka",
    ],
    accent: "indigo",
    badge: "CAD Design & 3D Modelling",
    breadcrumbName: "3D CAD Design",
    h1: "3D CAD Design & Modelling Services in Sri Lanka",
    intro:
      "Have a rough sketch, a physical sample, or an electronic circuit that needs a properly fitted enclosure? Vision Craft offers practical CAD design and 3D modelling in Sri Lanka focused on producing clean, print-ready geometry for functional prototyping and custom fabrication.",
    heroImage: "/images/showcase_cad.webp",
    heroImageAlt:
      "3D CAD modelling and parametric design prepared for FDM 3D printing",
    secondaryImage: "/images/custom_enclosures.webp",
    secondaryImageAlt:
      "Custom 3D printed sensor enclosure modelled to exact PCB dimensions",
    primaryCta: {
      label: "Submit a CAD Enquiry",
      href: "/portal",
    },
    secondaryCta: {
      label: "Chat on WhatsApp",
      href: "https://wa.me/94754339117?text=Hi%20Vision%20Craft!%20I%20need%20help%20with%203D%20CAD%20modelling%20or%20enclosure%20design.",
      external: true,
    },
    offeringsHeading: "CAD & Modelling Capabilities",
    offerings: [
      {
        title: "Parametric 3D Modelling",
        description:
          "Creating accurate solid models from hand sketches, dimensional drawings, reference photos, or written specifications.",
      },
      {
        title: "Custom Electronics Enclosures",
        description:
          "Housings designed around your PCB footprint, mounting standoffs, displays, buttons, cables, and ventilation slots.",
      },
      {
        title: "Reverse Engineering & Part Duplication",
        description:
          "Measuring existing physical components to recreate usable 3D CAD geometry for custom mounts or replacement parts.",
      },
      {
        title: "STL Repair & Print Preparation",
        description:
          "Fixing non-manifold meshes, checking wall thicknesses, adding clearances for snap-fits or screws, and optimising orientation for printing.",
      },
    ],
    highlightsHeading: "Designed for Real-World Fabrication",
    highlights: [
      "Clearances factored in for FDM 3D printing tolerances and mating parts",
      "Support for mounting bosses, screw holes, snap-fits, and heat-set inserts",
      "Exported in standard formats ready for prototyping or review",
      "Smooth hand-off directly into Vision Craft's 3D printing workflow",
    ],
    useCasesHeading: "Who Uses Our 3D Design Service",
    useCases: [
      {
        title: "Startups & Hardware Founders",
        description:
          "Turning rough product ideas and bare PCB assemblies into clean, presentable physical prototypes for demos and testing.",
      },
      {
        title: "Students & Researchers",
        description:
          "Modelling custom brackets, fluid/airflow housings, or mechanical assemblies needed for university capstone projects.",
      },
      {
        title: "Businesses & Makers",
        description:
          "Recreating small damaged plastic clips, covers, or custom adapters when original CAD files no longer exist.",
      },
    ],
    howToOrderHeading: "How to Start a CAD Design Request",
    steps: [
      {
        title: "Share your idea or dimensions",
        description:
          "Send sketches, photos, caliper measurements, or PCB dimension files via WhatsApp or your Customer Portal account.",
      },
      {
        title: "Review scope & modelling",
        description:
          "We confirm design requirements, tolerances, mounting hardware, and material choice before modelling your part.",
      },
      {
        title: "Approve & fabricate",
        description:
          "Once approved, we can move your CAD model straight into our 3D printing service for test fitting and final delivery.",
      },
    ],
    relatedSlugs: ["3d-printing", "pcb-design", "engineering-projects"],
    whatsappPrefill:
      "Hi Vision Craft! I need help with 3D CAD modelling or enclosure design.",
  },
  "pcb-design": {
    slug: "pcb-design",
    path: "/services/pcb-design",
    metaTitle: "PCB Design & Prototyping Services in Sri Lanka",
    metaDescription:
      "Custom single-sided PCB prototyping, Gerber preview and electronics layout support in Sri Lanka for students, makers, startups and engineers.",
    keywords: [
      "PCB design Sri Lanka",
      "PCB prototyping",
      "PCB fabrication Sri Lanka",
      "single-sided PCB Sri Lanka",
      "electronics prototyping",
      "Gerber viewer Sri Lanka",
    ],
    accent: "emerald",
    badge: "PCB Design & Prototyping • Sri Lanka",
    breadcrumbName: "PCB Design & Prototyping",
    h1: "PCB Design & Prototyping Services in Sri Lanka",
    intro:
      "Skip long overseas wait times when testing early hardware revisions. Vision Craft supports single-sided PCB fabrication and electronics prototyping in Sri Lanka, letting you upload Gerber files, inspect layers and drill paths in 3D, and move from schematic to bench-ready hardware.",
    heroImage: "/images/showcase_pcb.webp",
    heroImageAlt:
      "Single-sided copper-clad PCB prototype prepared for electronics testing in Sri Lanka",
    secondaryImage: "/images/pcb_services.webp",
    secondaryImageAlt:
      "Milled circuit board traces and drilled holes on a single-sided PCB prototype",
    primaryCta: {
      label: "Open PCB Gerber Studio",
      href: "/pcb-printing",
    },
    secondaryCta: {
      label: "Enquire on WhatsApp",
      href: "https://wa.me/94754339117?text=Hi%20Vision%20Craft!%20I'd%20like%20to%20enquire%20about%20PCB%20design%20or%20prototyping.",
      external: true,
    },
    offeringsHeading: "PCB & Electronics Prototyping Services",
    offerings: [
      {
        title: "Single-Sided PCB Fabrication",
        description:
          "Copper-clad board isolation routing with Excellon drill hole processing for rapid single-sided prototype boards ready for through-hole soldering.",
      },
      {
        title: "Gerber Upload & 3D Inspection",
        description:
          "Upload your exported Gerber ZIP package directly in our PCB Printing Studio to check board dimensions, traces, and drill hits before requesting a quote.",
      },
      {
        title: "Schematic & Layout Support",
        description:
          "Assistance converting breadboard circuits or rough block diagrams into tidy, prototype-friendly single-sided PCB layouts.",
      },
      {
        title: "Paired Enclosure Prototyping",
        description:
          "Combine your PCB prototype with a custom 3D printed enclosure designed around your exact board outline and connector positions.",
      },
    ],
    highlightsHeading: "Important Scope Note",
    highlights: [
      "Our in-house CNC fabrication strictly manufactures single-sided PCBs",
      "Standard Gerber and Excellon drill ZIP packages are supported",
      "Direct local quotation review before production starts",
      "Easy pairing with custom 3D printed enclosures for complete demos",
    ],
    useCasesHeading: "Ideal For",
    useCases: [
      {
        title: "Electronics & University Projects",
        description:
          "Moving power supply, sensor interface, relay driver, and microcontroller circuits off breadboards onto reliable soldered boards.",
      },
      {
        title: "Early Hardware Iteration",
        description:
          "Testing pinouts, spacing, and circuit behaviour locally before committing to multi-layer or overseas production runs.",
      },
      {
        title: "Custom Control & Sensor Modules",
        description:
          "Small-scale interface boards for IoT nodes, lab test jigs, automation controllers, and hobby robotics builds.",
      },
    ],
    howToOrderHeading: "How to Request a PCB Quote",
    steps: [
      {
        title: "Export Gerber & drill files",
        description:
          "Export your single-sided board layout as a standard ZIP containing copper layer, outline, and Excellon drill files.",
      },
      {
        title: "Preview in the PCB Studio",
        description:
          "Upload the ZIP in our PCB Printing Studio to verify board size, traces, and drill coordinates before submitting.",
      },
      {
        title: "Confirm quote & build",
        description:
          "Send your quote request via the portal or WhatsApp, and our team will review your files and confirm the final price.",
      },
    ],
    relatedSlugs: ["engineering-projects", "3d-design", "3d-printing"],
    whatsappPrefill:
      "Hi Vision Craft! I'd like to enquire about PCB design or prototyping.",
  },
  "engineering-projects": {
    slug: "engineering-projects",
    path: "/services/engineering-projects",
    metaTitle: "Engineering Projects, Robotics & IoT Solutions in Sri Lanka",
    metaDescription:
      "Custom engineering projects, robotics, embedded systems, IoT prototyping and automation solutions in Sri Lanka combining electronics, CAD and 3D printing.",
    keywords: [
      "engineering projects Sri Lanka",
      "robotics and embedded systems",
      "IoT prototyping Sri Lanka",
      "electronics prototyping",
      "automation projects",
      "custom engineering solutions",
    ],
    accent: "blue",
    badge: "Robotics • Embedded Systems • IoT",
    breadcrumbName: "Engineering Projects",
    h1: "Engineering Projects & Custom Solutions in Sri Lanka",
    intro:
      "Vision Craft brings together 3D printing, CAD modelling, single-sided PCB prototyping, and embedded electronics to help students, startups, researchers, and businesses in Sri Lanka turn functional concepts into working hardware prototypes.",
    heroImage: "/images/showcase_electronics.webp",
    heroImageAlt:
      "Embedded systems and robotics engineering prototype built with custom electronics",
    secondaryImage: "/images/electronic_projects.webp",
    secondaryImageAlt:
      "Custom electronic hardware assembly and prototyping work in Sri Lanka",
    primaryCta: {
      label: "Discuss Your Project",
      href: "https://wa.me/94754339117?text=Hi%20Vision%20Craft!%20I'd%20like%20to%20discuss%20an%20engineering%20project.",
      external: true,
    },
    secondaryCta: {
      label: "Open Customer Portal",
      href: "/portal",
    },
    offeringsHeading: "Engineering Areas We Support",
    offerings: [
      {
        title: "Robotics & Mechanical Prototyping",
        description:
          "Custom 3D printed robot frames, actuator mounts, gear brackets, and sensor rigs integrated with motors, controllers, and wiring.",
      },
      {
        title: "Embedded Systems & Microcontrollers",
        description:
          "Hardware integration and firmware development support for microcontroller-based monitoring, control, and data logging setups.",
      },
      {
        title: "IoT Prototypes & Sensor Nodes",
        description:
          "Complete prototype builds combining sensors, wireless telemetry modules, custom PCBs, and fitted weather-resistant enclosures.",
      },
      {
        title: "Automation & Custom Fixtures",
        description:
          "Practical small-scale automation demonstrators, relay control boards, test jigs, and bespoke enclosures tailored to your workflow.",
      },
    ],
    highlightsHeading: "Why Build Under One Roof",
    highlights: [
      "Seamless coordination between mechanical CAD, 3D printing, and electronics",
      "Enclosures sized directly to your final PCB and wiring harness",
      "Practical design choices suited to components available in Sri Lanka",
      "Clear milestone communication via WhatsApp and the Customer Portal",
    ],
    useCasesHeading: "Who We Work With",
    useCases: [
      {
        title: "Engineering Students & Teams",
        description:
          "Hardware prototyping, PCB fabrication, enclosure printing, and technical troubleshooting support for academic and competition projects.",
      },
      {
        title: "Startups & Innovators",
        description:
          "Building tangible proof-of-concept hardware units to validate ideas, run field trials, or demonstrate concepts to stakeholders.",
      },
      {
        title: "Small Businesses & Labs",
        description:
          "Developing custom enclosures, sensor mounts, monitoring prototypes, and one-off engineering fixtures without large minimum orders.",
      },
    ],
    howToOrderHeading: "How We Kick Off a Custom Project",
    steps: [
      {
        title: "Share your project brief",
        description:
          "Outline your goals, rough dimensions, components, or deadline via WhatsApp, email, or the Customer Portal.",
      },
      {
        title: "Scope the hardware & deliverables",
        description:
          "We break down what needs CAD modelling, 3D printing, PCB prototyping, or electronics integration and confirm a clear plan.",
      },
      {
        title: "Prototype, test & hand over",
        description:
          "We build and fit the parts together, keep you updated with progress, and arrange pickup or delivery across Sri Lanka.",
      },
    ],
    relatedSlugs: ["pcb-design", "3d-printing", "3d-design"],
    whatsappPrefill:
      "Hi Vision Craft! I'd like to discuss a custom engineering project.",
  },
};

export const SERVICE_LIST = Object.values(SERVICE_PAGES);
