class MembersController < ApplicationController
  rescue_from ActiveRecord::RecordNotFound, with: :render_member_not_found

  def show
    @member = Member.includes(:visit_logs).find(params[:id])
    @logs = @member.visit_logs.sort_by { |log| [log.visited_at.to_f, log.id] }.reverse
    @today_latest = @member.visit_logs
                            .where(visited_at: Time.zone.today.all_day)
                            .order(visited_at: :desc, id: :desc)
                            .first

    respond_to do |format|
      format.html
      format.json do
        render json: {
          id: @member.id,
          name: @member.name,
          member_code: @member.member_code,
          visit_logs: @logs.map { |log| log_json(log) },
          latest_visit_today: @today_latest ? log_json(@today_latest) : nil
        }
      end
    end
  end

  def create_visit_log
    member = Member.find(params[:member_id])
    attrs = params.fetch(:visit_log, ActionController::Parameters.new).permit(:source, :visited_at)
    attrs[:visited_at] = Time.zone.now if attrs[:visited_at].blank?

    created = nil
    member.transaction do
      member.lock!
      created = member.visit_logs.new(attrs)
      if created.invalid?
        if created.errors.of_kind?(:visited_at, :taken)
          return render(json: { error: "duplicate_visit_log" }, status: 409)
        end
        return render(json: { error: "validation_failed" }, status: 422)
      end
      created.save!
    end

    render json: log_json(created), status: 201
  rescue ActiveRecord::RecordNotUnique
    render json: { error: "duplicate_visit_log" }, status: 409
  end

  private

  def log_json(log)
    {
      id: log.id,
      member_id: log.member_id,
      source: log.source,
      visited_at: log.visited_at.utc.iso8601
    }
  end

  def render_member_not_found
    respond_to do |format|
      format.html { render plain: "Not Found", status: 404 }
      format.json { render json: { error: "member_not_found" }, status: 404 }
    end
  end
end
