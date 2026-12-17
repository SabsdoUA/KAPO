import { Link, useParams } from 'react-router-dom';
import { DeferredRoute, usePageModule } from './DeferredRoute';
import { Failure, type PageProps } from './listingUi';
import { useListing } from './api/catalog';

const loadDetails = () =>
  import('./ListingDetailPage').then((m) => m.ListingDetails);

export function Detail(props: PageProps) {
  const { id = '' } = useParams();
  return <ListingById id={id} {...props} />;
}

type ListingProps = PageProps & { id: string };
export function ListingById(props: ListingProps) {
  return (
    <DeferredRoute t={props.t}>
      <ListingResult {...props} />
    </DeferredRoute>
  );
}
function ListingResult({ id, ...props }: ListingProps) {
  // Load the detail module alongside the public request.
  const ListingDetails = usePageModule('ListingDetails', loadDetails);
  const item = useListing(id);
  const { t } = props;
  if (item.isPending || !ListingDetails)
    return (
      <article className="detail">
        <p className="sr-only" role="status">
          {t.loading}
        </p>
        <div className="detail-layout" aria-hidden="true">
          <div className="detail-gallery">
            <div className="detail-photo skeleton" />
          </div>
          <div className="detail-info">
            <div className="detail-card detail-summary">
              <div className="skeleton placeholder-title" />
              <div className="skeleton placeholder-line" />
            </div>
            <div className="detail-card detail-buy">
              <div className="skeleton placeholder-action" />
            </div>
          </div>
        </div>
      </article>
    );
  if (item.isError)
    return item.error.message === '404' ? (
      <p>
        {t.listingMissing} <Link to="/">{t.back}</Link>
      </p>
    ) : (
      <Failure
        t={t}
        message={t.listingFailed}
        retry={() => void item.refetch()}
      />
    );
  return (
    <ListingDetails
      key={JSON.stringify([id, props.accountId])}
      item={item.data}
      {...props}
    />
  );
}
