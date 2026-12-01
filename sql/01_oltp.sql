-- Application transactionnelle via scripts/novashop oltp-schema.
-- Les identifiants sont fournis par les sources ; aucune génération automatique.
CREATE TABLE IF NOT EXISTS public.clients (
    client_id INTEGER CONSTRAINT clients_pkey PRIMARY KEY,
    nom TEXT NOT NULL,
    prenom TEXT NOT NULL,
    email TEXT NOT NULL,
    telephone TEXT,
    adresse TEXT NOT NULL,
    ville TEXT NOT NULL,
    code_postal TEXT NOT NULL CONSTRAINT clients_code_postal_check CHECK (code_postal ~ '^[0-9]{5}$'),
    date_naissance DATE NOT NULL,
    updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    date_traitement TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT clock_timestamp()
);
CREATE TABLE IF NOT EXISTS public.categories (
    categorie_id INTEGER CONSTRAINT categories_pkey PRIMARY KEY,
    libelle TEXT NOT NULL,
    updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    date_traitement TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT clock_timestamp()
);
CREATE TABLE IF NOT EXISTS public.produits (
    produit_id INTEGER CONSTRAINT produits_pkey PRIMARY KEY,
    libelle TEXT NOT NULL,
    categorie_id INTEGER NOT NULL,
    prix NUMERIC(12,2) NOT NULL CONSTRAINT produits_prix_check CHECK (prix > 0),
    updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    date_traitement TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT clock_timestamp(),
    CONSTRAINT produits_categorie_fkey FOREIGN KEY (categorie_id) REFERENCES public.categories(categorie_id) ON DELETE NO ACTION
);
CREATE TABLE IF NOT EXISTS public.ventes (
    vente_id INTEGER CONSTRAINT ventes_pkey PRIMARY KEY,
    date_vente DATE NOT NULL,
    client_id INTEGER NOT NULL,
    produit_id INTEGER NOT NULL,
    quantite INTEGER NOT NULL CONSTRAINT ventes_quantite_check CHECK (quantite > 0),
    montant NUMERIC(12,2) NOT NULL,
    date_traitement TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT clock_timestamp(),
    CONSTRAINT ventes_client_fkey FOREIGN KEY (client_id) REFERENCES public.clients(client_id) ON DELETE NO ACTION,
    CONSTRAINT ventes_produit_fkey FOREIGN KEY (produit_id) REFERENCES public.produits(produit_id) ON DELETE NO ACTION
);
